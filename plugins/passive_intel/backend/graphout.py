"""Turn source data into graph entities/edges. Wording follows ReconUI's rule: passive data (InternetDB ports,
CPEs, CVEs, CT logs) can be stale or wrong, so CPEs/CVEs are LEADS TO VERIFY, never confirmed vulnerabilities."""
from app.sdk import EdgeOut, EntityOut

from .common import SERVICES

Item = EntityOut | EdgeOut


def profile_items(domain: str, prof: dict, rdap: dict) -> list[Item]:
    attrs = {"registrar": rdap.get("registrar"), "created": rdap.get("created"), "expires": rdap.get("expires"),
             "mx": ", ".join(prof["MX"]), "ns": ", ".join(prof["NS"]), "dmarc": prof["DMARC"][0] if prof["DMARC"] else "MISSING",
             "dkim_selectors": ", ".join(prof["DKIM"]), "saas_vendors": ", ".join(prof["vendors"]),
             "spf_ranges": ", ".join(prof["spf_ranges"]), "spf_third_party": ", ".join(prof["spf_third_party"]),
             "caa": ", ".join(prof["CAA"]), "profiled": True}
    out: list[Item] = [EntityOut("domain", domain, attrs={k: v for k, v in attrs.items() if v not in (None, "")})]
    for mx in prof["MX"]:
        name = mx.split()[-1].rstrip(".").lower() if mx.split() else ""
        if name:
            out += [EntityOut("host", name, attrs={"role": "mail server (MX)"}), EdgeOut("domain", domain, "host", name, "mx")]
    for ns in prof["NS"] + rdap.get("nameservers", []):
        name = ns.rstrip(".").lower()
        if name:
            out += [EntityOut("host", name, attrs={"role": "name server (NS)"}), EdgeOut("domain", domain, "host", name, "ns")]
    for cidr in prof["spf_ranges"]:
        value = cidr if "/" in cidr else (f"{cidr}/32" if ":" not in cidr else f"{cidr}/128")
        out += [EntityOut("netblock", value, attrs={"confidence": "high", "reason": f"declared in SPF of {domain}"}),
                EdgeOut("domain", domain, "netblock", value, "spf_declares")]
    for vendor in prof["vendors"]:
        out += [EntityOut("company", vendor, attrs={"kind": "SaaS vendor (from TXT verification)"}),
                EdgeOut("domain", domain, "company", vendor, "uses_saas")]
    return out


def host_items(domain: str, name: str, sources: set[str]) -> list[Item]:
    htype = "domain" if name == domain else "host"
    out: list[Item] = [EntityOut(htype, name, attrs={"sources": ", ".join(sorted(sources))})]
    if name != domain:
        out.append(EdgeOut("domain", domain, "host", name, "subdomain"))
    return out


def resolve_items(src_type: str, name: str, res: dict) -> list[Item]:
    from .common import is_global
    private = [ip for ip in res["ips"] if not is_global(ip)]
    attrs = {"cnames": " -> ".join(res["cnames"]), "dangling_cname": res["dangling_cname"] or None,
             "private_ip": bool(private) or None, "resolves": bool(res["ips"])}
    out: list[Item] = [EntityOut(src_type, name, attrs={k: v for k, v in attrs.items() if v not in (None, "")})]
    for c in res["cnames"]:
        out += [EntityOut("host", c), EdgeOut(src_type, name, "host", c, "cname")]
    for ip in res["ips"]:
        out += [EntityOut("ip", ip, attrs={"private": True} if ip in private else {}), EdgeOut(src_type, name, "ip", ip, "resolves_to")]
    return out


def ip_items(ip: str, owner: dict, idb: dict, ptr: str | None) -> list[Item]:
    rd = owner.get("rdap") or {}
    asn = owner["asns"][0] if owner.get("asns") else None
    tags = list(idb.get("tags", [])) + (["third-party"] if owner.get("shared") else [])
    attrs = {"holder": owner.get("holder"), "prefix": owner.get("prefix"), "asn": f"AS{asn['asn']}" if asn else None,
             "org": rd.get("org"), "netname": rd.get("netname"), "country": rd.get("country"),
             "shared": owner.get("shared") or None, "tags": ", ".join(tags), "ptr": ptr,
             "internetdb_ports": ", ".join(str(p) for p in idb.get("ports", [])), "enriched": True}
    out: list[Item] = [EntityOut("ip", ip, attrs={k: v for k, v in attrs.items() if v not in (None, "")})]
    if asn and asn.get("asn"):
        a = f"AS{asn['asn']}"
        out += [EntityOut("asn", a, f"{a} {asn.get('holder', '')}".strip(), {"holder": asn.get("holder", ""), "shared": owner.get("shared") or None}),
                EdgeOut("ip", ip, "asn", a, "announced_by")]
    if owner.get("prefix"):
        out += [EntityOut("netblock", owner["prefix"], attrs={"holder": owner.get("holder", ""), "shared": owner.get("shared") or None,
                                                               "confidence": "review", "reason": "routing prefix (RIPEstat)"}),
                EdgeOut("netblock", owner["prefix"], "ip", ip, "contains")]
    for name in dict.fromkeys(([ptr] if ptr else []) + [h.lower() for h in idb.get("hostnames", [])]):
        out += [EntityOut("host", name), EdgeOut("ip", ip, "host", name, "ptr" if name == ptr else "hostname")]
    for p in idb.get("ports", []):
        value = f"{ip}:{p}/tcp"
        out += [EntityOut("port", value, f"{p}/tcp {SERVICES.get(p, '')}".strip(), {"service": SERVICES.get(p, ""), "seen_by": "Shodan InternetDB"}),
                EdgeOut("ip", ip, "port", value, "has_port")]
    for cpe in idb.get("cpes", []):
        out += [EntityOut("software", cpe, attrs={"note": "Shodan's banner-based guess; version often missing"}),
                EdgeOut("ip", ip, "software", cpe, "runs")]
    for cve in idb.get("vulns", []):
        out += [EntityOut("vulnerability", cve.upper(), attrs={"note": "unverified lead from Shodan InternetDB - verify before reporting",
                                                               "nvd": f"https://nvd.nist.gov/vuln/detail/{cve.upper()}"}),
                EdgeOut("ip", ip, "vulnerability", cve.upper(), "possible_cve")]
    return out


def probe_items(ip: str, results: list[dict]) -> list[Item]:
    out: list[Item] = [EntityOut("ip", ip, attrs={"probed": True, "open_ports": ", ".join(str(r["port"]) for r in results)})]
    for r in results:
        port = f"{ip}:{r['port']}/tcp"
        h, t = r.get("http") or {}, r.get("tls") or {}
        attrs = {"state": "open", "service": r.get("service") or ("https" if t else "http" if h else ""), "banner": r.get("banner"),
                 "http_status": h.get("status"), "server": h.get("server"), "powered_by": h.get("powered_by"), "title": h.get("title"),
                 "redirect": h.get("location"), "tls_version": t.get("tls_version"), "seen_by": "active probe"}
        label = f"{r['port']}/tcp {attrs['service']}".strip()
        out += [EntityOut("port", port, label, {k: v for k, v in attrs.items() if v not in (None, "")}), EdgeOut("ip", ip, "port", port, "has_port")]
        if h.get("status"):
            url = f"{'https' if t else 'http'}://{ip}:{r['port']}/"
            out += [EntityOut("url", url, h.get("title") or url, {"http_status": h["status"], "server": h.get("server"), "title": h.get("title")}),
                    EdgeOut("port", port, "url", url, "serves")]
        subj = t.get("subject") or {}
        if subj or t.get("sans"):
            cn = subj.get("commonName") or (t.get("sans") or ["?"])[0]
            cert = f"CN={cn} (expires {t.get('not_after', '?')})"
            issuer = (t.get("issuer") or {}).get("organizationName") or (t.get("issuer") or {}).get("commonName", "")
            out += [EntityOut("certificate", cert, f"CN={cn}", {"issuer": issuer, "not_after": t.get("not_after"), "sans": ", ".join(t.get("sans", [])[:50])}),
                    EdgeOut("port", port, "certificate", cert, "presents")]
            for san in t.get("sans", [])[:50]:
                name = san.lstrip("*.").lower()
                if name and "." in name:
                    out += [EntityOut("host", name), EdgeOut("certificate", cert, "host", name, "san")]
    return out
