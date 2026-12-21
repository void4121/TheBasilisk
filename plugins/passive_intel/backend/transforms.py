"""Passive intel plugin (ReconUI merged in): Censys/Shodan-style coverage from free, keyless public sources.

Passive transforms only contact third-party services (CT logs, passive DNS, RDAP, RIPEstat, InternetDB, Google
DNS-over-HTTPS), never the target. `probe` is the one ACTIVE transform (scope-checked). Imports ONLY app.sdk.
"""
import asyncio
import ipaddress

from app.sdk import EdgeOut, EntityOut, FetchError, LogLine, fetch, get_setting, transform  # noqa: F401 (fetch re-used by tests)

from . import dns, sources
from .common import SHARED, check_domain, is_global, name_tokens, org_match
from .graphout import host_items, ip_items, probe_items, profile_items, resolve_items
from .probe import TOP_PORTS, active_scan, parse_ports
from .extras import *  # noqa: F401,F403  (more transforms, ADR 0017; the loader looks at this module's names)
from .people_intel import *  # noqa: F401,F403  (people / due-diligence transforms, ADR 0020)

NAME_TYPES = ["domain", "host"]


def _cap(key: str, default: int) -> int:
    try:
        return max(1, int(get_setting(key) or default))
    except (TypeError, ValueError):
        return default


async def _gather_limited(coros, limit: int):
    sem = asyncio.Semaphore(limit)

    async def run(c):
        async with sem:
            return await c
    return await asyncio.gather(*(run(c) for c in coros))


# ---- domains ------------------------------------------------------------------------------------------------
@transform(id="domain_profile", name="Domain profile (DNS, mail, SPF, registrar)", input_types=["domain"],
           output_types=["host", "netblock", "company"], passive=True, timeout=300,
           description="RDAP registration plus DNS over HTTPS: MX, NS, TXT, CAA, DMARC (flags missing), DKIM selectors, "
                       "SaaS vendors from TXT verification records, and IP ranges the org declares in SPF.")
async def domain_profile(inputs, options):
    for e in inputs:
        d = check_domain(e.value)
        prof, rdap = await asyncio.gather(dns.dns_profile(d), sources.domain_rdap(d))
        yield LogLine(f"{d}: {len(prof['MX'])} MX, {len(prof['NS'])} NS, DMARC {'present' if prof['DMARC'] else 'MISSING'}, "
                      f"{len(prof['DKIM'])} DKIM selectors, {len(prof['spf_ranges'])} SPF ranges, vendors: {', '.join(prof['vendors']) or '-'}")
        for item in profile_items(d, prof, rdap):
            yield item


@transform(id="subdomains", name="Subdomains (CT logs, passive DNS, archives)", input_types=["domain"],
           output_types=["host"], passive=True, timeout=600,
           description="crt.sh, CertSpotter, HackerTarget, AlienVault OTX and the Wayback Machine, in parallel. "
                       "Names are not resolved: run 'Resolve' on the ones you care about (or use 'Full passive footprint').")
async def subdomains(inputs, options):
    cap = _cap("max_subdomains", 1000)
    for e in inputs:
        d = check_domain(e.value)
        found, notes = await sources.subdomains(d)
        for src, note in notes.items():
            yield LogLine(f"  {src}: {note}", "stderr" if note.startswith("failed") else "stdout")
        names = sorted(found)[:cap]
        yield LogLine(f"{d}: {len(found)} unique names" + (f" (keeping the first {cap})" if len(found) > cap else ""), "result")
        for n in names:
            for item in host_items(d, n, found[n]):
                yield item


@transform(id="resolve", name="Resolve (DNS over HTTPS)", input_types=NAME_TYPES, output_types=["ip", "host"],
           passive=True, timeout=600,
           description="A/AAAA via Google DNS-over-HTTPS with CNAME chains. Flags dangling CNAMEs (possible takeover) "
                       "and public names that resolve to private addresses. Google, not you, queries the target's DNS.")
async def resolve(inputs, options):
    names = [(e.type, e.value.lower()) for e in inputs]
    results = await _gather_limited((dns.resolve(n) for _, n in names), 12)
    dangling = private = 0
    for (t, n), res in zip(names, results):
        dangling += res["dangling_cname"]
        private += any(not is_global(ip) for ip in res["ips"])
        for item in resolve_items(t, n, res):
            yield item
    yield LogLine(f"{len(names)} names resolved; {dangling} dangling CNAME(s), {private} resolving to private IPs", "result")


# ---- IPs ----------------------------------------------------------------------------------------------------
def _expand(inputs, limit: int = 256) -> list[str]:
    ips: list[str] = []
    for e in inputs:
        if e.type == "netblock":
            net = ipaddress.ip_network(e.value, strict=False)
            if net.num_addresses > limit:
                raise ValueError(f"{e.value}: too many addresses to enrich at once (max {limit}, i.e. a /24)")
            ips += [str(h) for h in (net.hosts() if net.num_addresses > 2 else net)]
        else:
            ips.append(str(ipaddress.ip_address(e.value)))
    return list(dict.fromkeys(ips))


async def _enrich_one(ip: str, owner: sources.Owner, orgs: list[str]) -> tuple[dict, dict, str | None]:
    async def idb():
        try:
            return await sources.internetdb(ip)
        except FetchError:
            return {}
    rec, data, ptr = await asyncio.gather(owner.lookup(ip, orgs), idb(), dns.reverse(ip))
    return rec, data, ptr


@transform(id="ip_enrich", name="IP enrichment (owner, ASN, InternetDB, rDNS)", input_types=["ip", "netblock"],
           output_types=["asn", "netblock", "host", "port", "software", "vulnerability"], passive=True, timeout=1800,
           description="RIPEstat prefix/ASN/holder, RDAP org/netname/country, reverse DNS, and Shodan InternetDB "
                       "(ports, hostnames, CPEs, CVEs, tags; keyless). Cloud/CDN space is tagged third-party. "
                       "CPEs/CVEs are unverified leads. Netblocks up to /24.")
async def ip_enrich(inputs, options):
    ips = [ip for ip in _expand(inputs) if is_global(ip)]
    if not ips:
        raise ValueError("no public IP addresses among the selected entities")
    owner = sources.Owner()
    done = 0
    for start in range(0, len(ips), 24):
        batch = ips[start:start + 24]
        results = await _gather_limited((_enrich_one(ip, owner, []) for ip in batch), 6)
        for ip, (rec, data, ptr) in zip(batch, results):
            for item in ip_items(ip, rec, data, ptr):
                yield item
        done += len(batch)
        yield LogLine(f"enriched {done}/{len(ips)}")


@transform(id="asn_prefixes", name="AS number → announced netblocks", input_types=["asn"], output_types=["netblock"],
           passive=True, timeout=300,
           description="Prefixes the AS announces (RIPEstat). Refuses cloud/CDN providers and ASes with more than 200 "
                       "prefixes: those are not the client's network.")
async def asn_prefixes(inputs, options):
    for e in inputs:
        num = e.value.upper().removeprefix("AS")
        if not num.isdigit():
            raise ValueError(f"not an AS number: {e.value!r}")
        prefixes, holder = await sources.ripe_prefixes(int(num))
        if SHARED.search(holder):
            yield LogLine(f"AS{num} ({holder}) is shared cloud/CDN/hosting space: not expanded.", "stderr")
            continue
        if len(prefixes) > 200:
            yield LogLine(f"AS{num} ({holder}) announces {len(prefixes)} prefixes: too big to be one client; not expanded.", "stderr")
            continue
        yield LogLine(f"AS{num} {holder}: {len(prefixes)} prefixes", "result")
        for p in prefixes:
            yield EntityOut("netblock", p, attrs={"holder": holder, "confidence": "review", "reason": f"announced by AS{num}"})
            yield EdgeOut("asn", f"AS{num}", "netblock", p, "announces")


# ---- organisations ------------------------------------------------------------------------------------------
@transform(id="org_netblocks", name="Organization → netblocks & ASNs (ARIN, RIPE)", input_types=["company"],
           output_types=["netblock", "asn"], passive=True, timeout=600,
           description="Searches ARIN (RDAP entities) and the RIPE database by name. Results carry a confidence "
                       "(high = ARIN name match, medium = RIPE text match). Candidates, not scope: confirm with the client.")
async def org_netblocks(inputs, options):
    for e in inputs:
        name = e.value.strip()[:120]
        if not name_tokens(name):
            raise ValueError(f"organization name too generic: {name!r}")
        arin, ripe = await asyncio.gather(sources.arin_org(name), sources.ripe_org(name), return_exceptions=True)
        if isinstance(arin, BaseException):
            yield LogLine(f"ARIN failed: {arin}", "stderr"); arin = {"cidrs": [], "asns": []}
        if isinstance(ripe, BaseException):
            yield LogLine(f"RIPE failed: {ripe}", "stderr"); ripe = []
        n = 0
        for c in arin["cidrs"]:
            ok = org_match(c["entity"], [name])
            yield EntityOut("netblock", c["cidr"], attrs={"confidence": "high" if ok else "review", "reason": f"ARIN entity {c['entity']}"})
            yield EdgeOut("company", e.value, "netblock", c["cidr"], "registered")
            n += 1
        for a in arin["asns"]:
            if a.get("asn"):
                yield EntityOut("asn", f"AS{a['asn']}", attrs={"holder": a["entity"]})
                yield EdgeOut("company", e.value, "asn", f"AS{a['asn']}", "registered")
        for o in ripe:
            ok = org_match(o["text"], [name])
            if o["type"] == "net":
                for cidr in o["cidrs"]:
                    yield EntityOut("netblock", cidr, attrs={"confidence": "medium" if ok else "review", "reason": f"RIPE: {o['text'][:80]}"})
                    yield EdgeOut("company", e.value, "netblock", cidr, "registered")
                    n += 1
            elif o.get("asn", "").isdigit():
                yield EntityOut("asn", f"AS{o['asn']}", attrs={"holder": o["text"][:80]})
                yield EdgeOut("company", e.value, "asn", f"AS{o['asn']}", "registered")
        yield LogLine(f"{name}: {n} candidate netblocks (review them before adding anything to scope)", "result")


@transform(id="org_domains", name="Organization → related domains (certificates)", input_types=["company"],
           output_types=["domain"], passive=True, timeout=300,
           description="Base domains found in certificates that mention the organization name (crt.sh). Noisy: "
                       "every result is a lead to confirm with the client.")
async def org_domains(inputs, options):
    for e in inputs:
        doms = await sources.crt_org_pivot(e.value.strip()[:120])
        top = sorted(doms.items(), key=lambda kv: -kv[1])[:100]
        yield LogLine(f"{e.value}: {len(doms)} base domains in matching certificates", "result")
        for d, count in top:
            yield EntityOut("domain", d, attrs={"confidence": "review", "reason": f"{count} certificate name(s) mention {e.value}"})
            yield EdgeOut("company", e.value, "domain", d, "certificate_mentions")


# ---- pipeline -----------------------------------------------------------------------------------------------
@transform(id="footprint", name="Full passive footprint (pipeline)", input_types=["domain"],
           output_types=["host", "ip", "asn", "netblock", "port", "software", "vulnerability", "company"], passive=True,
           timeout=3600,
           description="Domain profile → subdomains → resolve → enrich every public IP (owner, ASN, InternetDB). "
                       "Always passive; never escalates to active scanning. Cloud/CDN IPs are tagged third-party.")
async def footprint(inputs, options):
    for e in inputs:
        d = check_domain(e.value)
        yield LogLine(f"[1/4] profile {d}")
        async for item in domain_profile([e], options):
            yield item
        yield LogLine(f"[2/4] subdomains of {d}")
        found, notes = await sources.subdomains(d)
        yield LogLine("      " + ", ".join(f"{k}: {v}" for k, v in notes.items()))
        names = sorted(set(found) | {d})[:_cap("max_subdomains", 1000)]
        for n in names:
            for item in host_items(d, n, found.get(n, {"input"})):
                yield item
        yield LogLine(f"[3/4] resolving {len(names)} names")
        results = await _gather_limited((dns.resolve(n) for n in names), 12)
        ips: list[str] = []
        for n, res in zip(names, results):
            for item in resolve_items("domain" if n == d else "host", n, res):
                yield item
            ips += [ip for ip in res["ips"] if is_global(ip)]
        ips = list(dict.fromkeys(ips))[:_cap("enrich_cap", 512)]
        yield LogLine(f"[4/4] enriching {len(ips)} public IPs")
        owner = sources.Owner()
        for start in range(0, len(ips), 24):
            batch = ips[start:start + 24]
            recs = await _gather_limited((owner.lookup(ip) for ip in batch), 6)
            own = [ip for ip, r in zip(batch, recs) if not r["shared"]]
            extra = dict(zip(own, await _gather_limited((_enrich_one(ip, owner, []) for ip in own), 6)))
            for ip, rec in zip(batch, recs):
                data, ptr = (extra[ip][1], extra[ip][2]) if ip in extra else ({}, None)
                for item in ip_items(ip, rec, data, ptr):
                    yield item
            yield LogLine(f"      {min(start + 24, len(ips))}/{len(ips)} IPs")
        yield LogLine(f"{d}: done. Discovered assets are CANDIDATES, not scope: confirm ownership before any active test.", "result")


# ---- active -------------------------------------------------------------------------------------------------
@transform(id="probe", name="Light active probe (ports, banners, TLS, HTTP)", input_types=["ip"],
           output_types=["port", "url", "certificate", "host"], passive=False, timeout=1800,
           description="TCP connect to ~50 common ports, then banner / TLS certificate / HTTP title for each open port. "
                       "No exploits, logins or fuzzing. ACTIVE: only on in-scope IPs you are authorised to test.")
async def probe(inputs, options):
    ports = parse_ports(str(options.get("ports") or get_setting("probe_ports") or "")) or TOP_PORTS
    timeout = float(_cap("probe_timeout", 3))
    for e in inputs:
        ip = str(ipaddress.ip_address(e.value))
        yield LogLine(f"probing {ip}: {len(ports)} ports, {timeout:.0f}s timeout")
        found = await active_scan(ip, ports, timeout)
        yield LogLine(f"{ip}: {len(found)} open: {', '.join(str(f['port']) for f in found) or 'none'}", "result")
        for item in probe_items(ip, found):
            yield item
