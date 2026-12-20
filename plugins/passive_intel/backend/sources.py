"""Keyless public data sources: subdomains (CT logs, passive DNS, archives), RDAP, RIPEstat, Shodan InternetDB,
ARIN/RIPE registry search. Every source is best-effort: a failure returns an empty result plus an error note."""
import asyncio
import ipaddress
import re
from urllib.parse import quote

from app.sdk import FetchError, fetch

from .common import SHARED, base_domain, clean_name, org_match, range_to_cidrs


def _fn(vcard) -> str | None:
    """Full name from a jCard (RDAP vcardArray)."""
    try:
        return next((v[3] for v in (vcard or [None, []])[1] if v[0] == "fn"), None)
    except (IndexError, TypeError):
        return None


# ---- subdomain sources: each returns a set of raw names ----------------------------------------------------
async def src_crtsh(d: str) -> set[str]:
    j = await fetch(f"https://crt.sh/?q=%25.{d}&output=json", timeout=60, retries=3)
    return {n for row in (j if isinstance(j, list) else []) for n in str(row.get("name_value", "")).splitlines()}


async def src_certspotter(d: str) -> set[str]:
    j = await fetch("https://api.certspotter.com/v1/issuances",
                    params={"domain": d, "include_subdomains": "true", "expand": "dns_names"}, timeout=40)
    return {n for row in (j if isinstance(j, list) else []) for n in row.get("dns_names", [])}


async def src_hackertarget(d: str) -> set[str]:
    t = await fetch("https://api.hackertarget.com/hostsearch/", params={"q": d}, as_json=False)
    if not t or t.lower().startswith(("error", "api count")):
        return set()
    return {line.split(",")[0] for line in t.splitlines()}


async def src_otx(d: str) -> set[str]:
    j = await fetch(f"https://otx.alienvault.com/api/v1/indicators/domain/{d}/passive_dns")
    return {r.get("hostname", "") for r in (j.get("passive_dns", []) if isinstance(j, dict) else [])}


async def src_wayback(d: str) -> set[str]:
    t = await fetch("https://web.archive.org/cdx/search/cdx",
                    params={"url": f"*.{d}", "output": "txt", "fl": "original", "collapse": "urlkey", "limit": "5000"},
                    timeout=60, as_json=False)
    return {m.group(1) for line in (t or "").splitlines() if (m := re.match(r"https?://([^/:]+)", line))}


SOURCES = {"crt.sh": src_crtsh, "certspotter": src_certspotter, "hackertarget": src_hackertarget,
           "otx": src_otx, "wayback": src_wayback}


async def subdomains(domain: str) -> tuple[dict[str, set[str]], dict[str, str]]:
    """({name: {sources}}, {source: "N names" or error}) from all sources in parallel."""
    names = list(SOURCES)
    results = await asyncio.gather(*(SOURCES[n](domain) for n in names), return_exceptions=True)
    found: dict[str, set[str]] = {}
    notes: dict[str, str] = {}
    for n, res in zip(names, results):
        if isinstance(res, BaseException):
            notes[n] = f"failed: {res}" if isinstance(res, FetchError) else f"failed: {type(res).__name__}"
            continue
        cleaned = {c for c in (clean_name(x, domain) for x in res) if c}
        notes[n] = f"{len(cleaned)} names"
        for c in cleaned:
            found.setdefault(c, set()).add(n)
    return found, notes


# ---- domain + IP registration ------------------------------------------------------------------------------
async def domain_rdap(domain: str) -> dict:
    try:
        d = await fetch(f"https://rdap.org/domain/{domain}", ok_status=(200, 404))
    except FetchError:
        return {}
    if not d:
        return {}
    ev = {e.get("eventAction"): e.get("eventDate") for e in d.get("events", [])}
    reg = next((_fn(e.get("vcardArray")) for e in d.get("entities", []) if "registrar" in e.get("roles", [])), None)
    return {"registrar": reg, "created": ev.get("registration"), "expires": ev.get("expiration"),
            "nameservers": [str(n.get("ldhName", "")).lower() for n in d.get("nameservers", [])]}


async def internetdb(ip: str) -> dict:
    """Shodan InternetDB (keyless): ports, hostnames, cpes, vulns, tags. {} if Shodan has not seen the IP."""
    d = await fetch(f"https://internetdb.shodan.io/{ip}", ok_status=(200, 404), retries=1)
    return d if isinstance(d, dict) and "detail" not in d else {}


async def ripe_prefix(ip: str) -> dict:
    d = await fetch("https://stat.ripe.net/data/prefix-overview/data.json", params={"resource": ip})
    data = d.get("data", {}) if isinstance(d, dict) else {}
    return {"prefix": data.get("resource"), "asns": [{"asn": a.get("asn"), "holder": a.get("holder") or ""} for a in data.get("asns", [])]}


async def ripe_prefixes(asn: int) -> tuple[list[str], str]:
    """Announced prefixes of an AS and its holder name."""
    d, o = await asyncio.gather(fetch("https://stat.ripe.net/data/announced-prefixes/data.json", params={"resource": f"AS{asn}"}),
                                fetch("https://stat.ripe.net/data/as-overview/data.json", params={"resource": f"AS{asn}"}))
    prefixes = sorted({p["prefix"] for p in (d.get("data", {}).get("prefixes", []) if isinstance(d, dict) else [])})
    holder = (o.get("data", {}).get("holder") if isinstance(o, dict) else "") or ""
    return prefixes, holder


async def rdap_ip(ip: str) -> dict:
    d = await fetch(f"https://rdap.org/ip/{ip}", ok_status=(200, 404))
    if not d:
        return {}
    org = next((n for e in d.get("entities", []) if (n := _fn(e.get("vcardArray")))), None)
    cidrs = [f"{c.get('v4prefix') or c.get('v6prefix')}/{c.get('length')}" for c in d.get("cidr0_cidrs", [])]
    return {"netname": d.get("name"), "org": org, "country": d.get("country"), "cidrs": cidrs}


class Owner:
    """IP -> prefix/ASN/holder (RIPEstat) + RDAP, cached per prefix for one transform run (cuts API calls a lot)."""

    def __init__(self):
        self.known: list[tuple[ipaddress._BaseNetwork, dict]] = []
        self.rdap: dict[str, dict] = {}
        self.lock = asyncio.Lock()

    async def lookup(self, ip: str, orgs: list[str] = (), rdap_shared: bool = False) -> dict:
        addr = ipaddress.ip_address(ip)
        info = next((i for n, i in self.known if addr in n), None)
        if info is None:
            try:
                info = await ripe_prefix(ip)
            except FetchError:
                info = {}
            try:
                self.known.append((ipaddress.ip_network(info["prefix"]), info))
            except (KeyError, TypeError, ValueError):
                pass
        holder = " | ".join(a["holder"] for a in info.get("asns", []) if a["holder"])
        rec = {"prefix": info.get("prefix"), "asns": info.get("asns", []), "holder": holder, "shared": bool(SHARED.search(holder))}
        if rdap_shared or not rec["shared"]:
            key = info.get("prefix") or ip
            if key not in self.rdap:
                try:
                    self.rdap[key] = await rdap_ip(ip)
                except FetchError:
                    self.rdap[key] = {}
            rec["rdap"] = self.rdap[key]
            rec["org_match"] = org_match(f"{holder} {rec['rdap'].get('org')} {rec['rdap'].get('netname')}", list(orgs))
        return rec


# ---- organisation -> registries / certificates --------------------------------------------------------------
async def arin_org(name: str) -> dict:
    out: dict = {"entities": [], "cidrs": [], "asns": []}
    j = await fetch("https://rdap.arin.net/registry/entities", params={"fn": name + "*"}, timeout=40, ok_status=(200, 404))
    for ent in (j.get("entitySearchResults", []) if isinstance(j, dict) else [])[:10]:
        h = ent.get("handle")
        if not h or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", h):
            continue
        fn = _fn(ent.get("vcardArray")) or h
        try:
            e = await fetch(f"https://rdap.arin.net/registry/entity/{quote(h)}", ok_status=(200, 404))
        except FetchError:
            continue
        out["entities"].append({"handle": h, "name": fn})
        for n in e.get("networks", []) if isinstance(e, dict) else []:
            for c in n.get("cidr0_cidrs", []):
                out["cidrs"].append({"cidr": f"{c.get('v4prefix') or c.get('v6prefix')}/{c.get('length')}", "entity": fn})
        for a in e.get("autnums", []) if isinstance(e, dict) else []:
            out["asns"].append({"asn": a.get("startAutnum"), "entity": fn})
        await asyncio.sleep(0.5)  # be polite to ARIN
    return out


async def ripe_org(name: str) -> list[dict]:
    q = [("query-string", name), ("type-filter", "inetnum"), ("type-filter", "inet6num"), ("type-filter", "aut-num"),
         ("flags", "no-referenced"), ("flags", "no-irt")]
    j = await fetch("https://rest.db.ripe.net/search.json", params=q, timeout=40, ok_status=(200, 404))  # type: ignore[arg-type]
    try:
        objs = j["objects"]["object"]
    except (KeyError, TypeError):
        return []
    out = []
    for o in objs:
        attrs: dict[str, list[str]] = {}
        for a in o.get("attributes", {}).get("attribute", []):
            attrs.setdefault(a["name"], []).append(a["value"])
        text = " ".join(attrs.get("descr", []) + attrs.get("netname", []) + attrs.get("org-name", []) + attrs.get("as-name", []))
        if o.get("type") in ("inetnum", "inet6num"):
            key = attrs.get("inetnum", attrs.get("inet6num", [""]))[0]
            out.append({"type": "net", "cidrs": range_to_cidrs(key) if "-" in key else [key], "text": text})
        elif o.get("type") == "aut-num":
            out.append({"type": "asn", "asn": attrs.get("aut-num", [""])[0].upper().replace("AS", ""), "text": text})
    return out


async def crt_org_pivot(name: str) -> dict[str, int]:
    """Base domains in certificates whose subject mentions the org name (noisy: review every result)."""
    j = await fetch("https://crt.sh/", params={"q": name, "output": "json"}, timeout=60, retries=2)
    doms: dict[str, int] = {}
    for row in (j if isinstance(j, list) else []):
        for n in str(row.get("name_value", "")).splitlines():
            b = base_domain(n.strip().lstrip("*."))
            if b and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}", b):
                doms[b] = doms.get(b, 0) + 1
    return doms
