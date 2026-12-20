"""DNS over HTTPS (Google's JSON API, keyless) and the domain DNS profile (MX, NS, TXT, DMARC, DKIM, SPF)."""
import asyncio
import re

from app.sdk import FetchError, fetch

from .common import DKIM_SELECTORS, VENDOR_TXT, base_domain

DOH = "https://dns.google/resolve"
RTYPES = {"A": 1, "NS": 2, "CNAME": 5, "PTR": 12, "MX": 15, "TXT": 16, "AAAA": 28, "CAA": 257}


async def doh(name: str, rtype: str = "A") -> dict:
    """{"status": DNS rcode or None, "answers": [(type number, data), ...]}. Never raises."""
    try:
        d = await fetch(DOH, params={"name": name, "type": rtype}, timeout=15, retries=1)
    except FetchError:
        return {"status": None, "answers": []}
    answers = []
    for a in d.get("Answer", []) if isinstance(d, dict) else []:
        data = str(a.get("data", ""))
        if a.get("type") == 16:
            data = data.replace('" "', "").strip('"')
        answers.append((a.get("type"), data))
    return {"status": d.get("Status") if isinstance(d, dict) else None, "answers": answers}


async def spf_walk(domain: str, base: str, depth: int = 0, seen: set | None = None) -> tuple[set[str], set[str]]:
    """IP ranges the org declares in SPF (following same-org includes, depth <= 3) and third-party includes."""
    seen = seen if seen is not None else set()
    ranges: set[str] = set()
    third: set[str] = set()
    if depth > 3 or domain in seen:
        return ranges, third
    seen.add(domain)
    for _, txt in (await doh(domain, "TXT"))["answers"]:
        if "v=spf1" not in txt.lower():
            continue
        for tok in txt.split():
            tl = tok.lower()
            if tl.startswith(("ip4:", "ip6:")):
                ranges.add(tl.split(":", 1)[1])
            elif tl.startswith(("include:", "redirect=")):
                inc = re.split(r"[:=]", tl, maxsplit=1)[1]
                if base_domain(inc) == base:
                    r, t = await spf_walk(inc, base, depth + 1, seen)
                    ranges |= r
                    third |= t
                else:
                    third.add(inc)
    return ranges, third


async def dns_profile(domain: str) -> dict:
    """Everything the Domains view shows about a domain's DNS."""
    types = ("A", "AAAA", "MX", "NS", "TXT", "CAA")
    res = await asyncio.gather(*(doh(domain, t) for t in types), doh("_dmarc." + domain, "TXT"),
                               *(doh(f"{s}._domainkey.{domain}", "TXT") for s in DKIM_SELECTORS))
    out = {t: [d for _, d in r["answers"]] for t, r in zip(types, res)}
    out["DMARC"] = [d for _, d in res[len(types)]["answers"] if "v=dmarc1" in d.lower()]
    out["DKIM"] = [s for s, r in zip(DKIM_SELECTORS, res[len(types) + 1:]) if r["answers"]]
    txt = " ".join(out["TXT"]).lower()
    out["vendors"] = sorted({v for k, v in VENDOR_TXT.items() if k in txt})
    ranges, third = await spf_walk(domain, base_domain(domain) or domain)
    out["spf_ranges"] = sorted(ranges)
    out["spf_third_party"] = sorted(third)
    return out


async def resolve(name: str) -> dict:
    """A + AAAA lookup with the CNAME chain; flags a dangling CNAME (CNAME present, NXDOMAIN, no address)."""
    a, aaaa = await asyncio.gather(doh(name, "A"), doh(name, "AAAA"))
    ips = [d for t, d in a["answers"] + aaaa["answers"] if t in (1, 28)]
    cnames = list(dict.fromkeys(d.rstrip(".").lower() for t, d in a["answers"] if t == 5))
    return {"ips": list(dict.fromkeys(ips)), "cnames": cnames,
            "dangling_cname": bool(cnames) and not ips and a["status"] == 3, "nxdomain": a["status"] == 3}


def ptr_name(ip: str) -> str:
    import ipaddress
    return ipaddress.ip_address(ip).reverse_pointer


async def reverse(ip: str) -> str | None:
    r = await doh(ptr_name(ip), "PTR")
    names = [d.rstrip(".").lower() for t, d in r["answers"] if t == 12]
    return names[0] if names else None
