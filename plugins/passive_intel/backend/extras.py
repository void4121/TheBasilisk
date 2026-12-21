"""More passive_intel transforms (ReconUI's extension list, ADR 0017): code leaks, breaches, archived documents +
metadata, cloud buckets, BGP neighbours, APNIC/LACNIC/AFRINIC search, DNS history. Imports ONLY app.sdk + own files.
"""
import ipaddress
import json
import re
import tempfile
import time
from pathlib import Path

from app.sdk import EdgeOut, EntityOut, FetchError, LogLine, fetch, get_secret, plugin_data_dir, run_process, transform

from .common import check_domain, name_tokens

__all__ = ["code_leaks", "hibp_domain", "archived_documents", "document_metadata", "cloud_buckets", "asn_neighbours",
           "rir_org_search", "dns_history", "cve_enrich"]
LEAK_WORDS = ["password", "secret", "api_key", "token"]
DOC_TYPES = r"application/(pdf|msword|vnd\.openxmlformats.*|vnd\.ms-.*|vnd\.oasis\.opendocument.*)"
BUCKET_SUFFIXES = ["", "-backup", "-backups", "-dev", "-prod", "-staging", "-test", "-assets", "-static", "-media", "-files",
                   "-data", "-public", "-private", "-uploads", "-logs", "-web", "-www", "-images", "-docs"]
RDAP_RIRS = {"APNIC": "https://rdap.apnic.net", "LACNIC": "https://rdap.lacnic.net/rdap", "AFRINIC": "https://rdap.afrinic.net/rdap"}
META_PEOPLE = ("Author", "Creator", "LastModifiedBy", "Manager")
META_SOFTWARE = ("Producer", "CreatorTool", "Application", "Software")
TOOLISH = re.compile(r"microsoft|word|excel|powerpoint|acrobat|pdf|adobe|libreoffice|openoffice|writer|latex|tex|"
                     r"office|ghostscript|quartz|printer|scanner|\d+\.\d+", re.I)


# ---- code leaks ---------------------------------------------------------------------------------------------
@transform(id="code_leaks", name="Code search: domain in public repos (GitHub/GitLab)", input_types=["domain"], output_types=["url"],
           passive=True, timeout=300,
           description="Searches public code on GitHub (and GitLab if a token is set) for the domain next to words like "
                       "password, secret, api_key, token. Needs a GitHub token in Plugins & API keys → Passive intel.")
async def code_leaks(inputs, options):
    gh, gl = get_secret("github_token"), get_secret("gitlab_token")
    if not gh and not gl:
        raise ValueError("set a GitHub token (and/or GitLab token) in Plugins & API keys → Passive intel: code search needs a login")
    for e in inputs:
        d = check_domain(e.value)
        seen: set[str] = set()
        for word in LEAK_WORDS:
            if gh:
                try:
                    j = await fetch("https://api.github.com/search/code", params={"q": f'"{d}" {word}', "per_page": "50"},
                                    headers={"Authorization": f"Bearer {gh}", "Accept": "application/vnd.github+json"}, retries=1)
                    for it in (j.get("items") or [] if isinstance(j, dict) else []):
                        url = str(it.get("html_url", ""))
                        if url.startswith("https://github.com/") and url not in seen:
                            seen.add(url)
                            yield EntityOut("url", url, f"{(it.get('repository') or {}).get('full_name', '')}/{it.get('path', '')}",
                                            {"source": "GitHub code search", "keyword": word, "repo": (it.get("repository") or {}).get("full_name")})
                            yield EdgeOut("domain", d, "url", url, "mentioned_in_code")
                except FetchError as exc:
                    yield LogLine(f"GitHub ({word}): {exc}", "stderr")
            if gl:
                try:
                    j = await fetch("https://gitlab.com/api/v4/search", params={"scope": "blobs", "search": f"{d} {word}"},
                                    headers={"PRIVATE-TOKEN": gl}, retries=1)
                    for it in (j if isinstance(j, list) else []):
                        url = f"https://gitlab.com/projects/{int(it.get('project_id', 0))}"
                        key = f"{url}:{it.get('path')}"
                        if it.get("project_id") and key not in seen:
                            seen.add(key)
                            yield EntityOut("url", url, f"GitLab project {it.get('project_id')}: {it.get('path', '')}",
                                            {"source": "GitLab blob search", "keyword": word, "path": it.get("path")})
                            yield EdgeOut("domain", d, "url", url, "mentioned_in_code")
                except FetchError as exc:
                    yield LogLine(f"GitLab ({word}): {exc}", "stderr")
        yield LogLine(f"{d}: {len(seen)} code hits (review them: matches are not necessarily secrets)")


# ---- breaches -----------------------------------------------------------------------------------------------
@transform(id="hibp_domain", name="Breaches of this site (Have I Been Pwned)", input_types=["domain"], output_types=["breach"],
           passive=True, timeout=60,
           description="Known data breaches OF the service at this domain (e.g. its user database leaked). No key needed. "
                       "For which of the domain's email addresses were breached, use People OSINT → Email → breaches.")
async def hibp_domain(inputs, options):
    for e in inputs:
        d = check_domain(e.value)
        rows = await fetch("https://haveibeenpwned.com/api/v3/breaches", params={"domain": d})
        rows = rows if isinstance(rows, list) else []
        yield LogLine(f"{d}: {len(rows)} known breaches")
        for b in rows:
            name = str(b.get("Name", ""))
            if name:
                yield EntityOut("breach", name, str(b.get("Title") or name), {"date": b.get("BreachDate"), "data": b.get("DataClasses", []),
                                                                          "pwn_count": b.get("PwnCount")})
                yield EdgeOut("domain", d, "breach", name, "breached")


# ---- documents ----------------------------------------------------------------------------------------------
@transform(id="archived_documents", name="Documents of a domain (Wayback Machine)", input_types=["domain"], output_types=["url"],
           passive=True, timeout=180,
           description="PDF / Office documents the Internet Archive has saved from this domain. Then run 'Document "
                       "metadata' on them to find author names, user names and software.")
async def archived_documents(inputs, options):
    for e in inputs:
        d = check_domain(e.value)
        rows = await fetch("https://web.archive.org/cdx/search/cdx",
                           params={"url": f"{d}/*", "output": "json", "collapse": "urlkey", "limit": "300",
                                   "filter": ["statuscode:200", f"mimetype:{DOC_TYPES}"], "fl": "timestamp,original,mimetype"},
                           timeout=60)
        rows = rows[1:] if isinstance(rows, list) and rows and rows[0] and rows[0][0] == "timestamp" else (rows if isinstance(rows, list) else [])
        yield LogLine(f"{d}: {len(rows)} archived documents")
        for ts, original, mime in (r for r in rows if isinstance(r, list) and len(r) == 3):
            if not str(original).startswith(("http://", "https://")):
                continue
            yield EntityOut("url", original, original.rsplit("/", 1)[-1][:120] or original,
                            {"mimetype": mime, "archived": f"https://web.archive.org/web/{ts}id_/{original}", "archived_at": ts})
            yield EdgeOut("domain", d, "url", original, "has_document")


def parse_exif(meta: dict) -> dict[str, list[str]]:
    """People, software, company from one exiftool -json record."""
    out: dict[str, list[str]] = {"person": [], "software": [], "company": []}
    for k in META_PEOPLE:
        v = str(meta.get(k) or "").strip()
        if v and not TOOLISH.search(v) and len(v) <= 80:
            out["person"].append(v)
    for k in META_SOFTWARE:
        v = str(meta.get(k) or "").strip()
        if v:
            out["software"].append(v[:120])
    if str(meta.get("Company") or "").strip():
        out["company"].append(str(meta["Company"]).strip()[:120])
    return {k: list(dict.fromkeys(v)) for k, v in out.items()}


@transform(id="document_metadata", name="Document metadata (archived copy, exiftool)", input_types=["url"],
           output_types=["person", "software", "company"], passive=True, timeout=600,
           description="Downloads the Wayback Machine copy of a document found by 'Documents of a domain' and reads its "
                       "metadata with exiftool: authors, last editor, company, software. Only archived copies are "
                       "fetched (never the live site). Needs exiftool.")
async def document_metadata(inputs, options):
    work = plugin_data_dir("passive_intel") / "documents"
    work.mkdir(parents=True, exist_ok=True)
    for e in inputs:
        src = str(e.attrs.get("archived") or "")
        if not src.startswith("https://web.archive.org/web/"):
            yield LogLine(f"{e.value}: no archived copy (run 'Documents of a domain' first); skipped", "stderr")
            continue
        try:
            body = await fetch(src, as_bytes=True, timeout=90, max_bytes=40 * 1024 * 1024)
        except FetchError as exc:
            yield LogLine(f"{e.value}: {exc}", "stderr")
            continue
        with tempfile.NamedTemporaryFile(dir=work, suffix=Path(e.value).suffix[:8] or ".bin", delete=False) as f:
            f.write(body)
            path = Path(f.name)
        try:
            proc = run_process(["exiftool", "-json", "-charset", "utf8", str(path)], allow={"exiftool"})
            lines = [ln.text async for ln in proc]
        finally:
            path.unlink(missing_ok=True)
        try:
            meta = (json.loads("\n".join(lines)) or [{}])[0]
        except (ValueError, IndexError):
            yield LogLine(f"{e.value}: exiftool gave no readable output", "stderr")
            continue
        found = parse_exif(meta)
        yield LogLine(f"{e.value}: {sum(map(len, found.values()))} facts")
        yield EntityOut("url", e.value, attrs={k: str(meta[k])[:200] for k in ("Title", "CreateDate", "ModifyDate", "PageCount") if meta.get(k)})
        for t, rel in (("person", "authored_by"), ("software", "made_with"), ("company", "owned_by")):
            for v in found[t]:
                yield EntityOut(t, v)
                yield EdgeOut("url", e.value, t, v, rel)


# ---- cloud buckets ------------------------------------------------------------------------------------------
def bucket_names(domain: str) -> list[str]:
    base = domain.split(".")[0]
    flat = domain.replace(".", "-")
    names = [base + s for s in BUCKET_SUFFIXES] + [flat, domain, f"www-{base}", f"{base}-com"]
    return [n for n in dict.fromkeys(names) if re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", n)][:30]


async def _probe(url: str) -> str | None:
    """'public' (listing readable), 'private' (exists, denied) or None (does not exist / unknown)."""
    try:
        await fetch(url, as_json=False, retries=0, timeout=10, max_bytes=200_000)
        return "public"
    except FetchError as exc:
        return "private" if exc.status in (400, 401, 403) else None


@transform(id="cloud_buckets", name="Cloud storage buckets (S3, Google, Azure)", input_types=["domain"], output_types=["bucket"],
           passive=False, timeout=600,
           description="Guesses bucket names from the domain (acme, acme-backup, acme-dev...) and checks whether they "
                       "exist on Amazon S3, Google Cloud Storage and Azure Blob, and whether anyone can list them. "
                       "ACTIVE: probes storage that may belong to the target.")
async def cloud_buckets(inputs, options):
    for e in inputs:
        d = check_domain(e.value)
        found = 0
        for n in bucket_names(d):
            checks = [("Amazon S3", f"https://{n}.s3.amazonaws.com/"), ("Google Cloud Storage", f"https://storage.googleapis.com/{n}/")]
            az = n.replace("-", "").replace(".", "")
            if 3 <= len(az) <= 24:
                checks.append(("Azure Blob", f"https://{az}.blob.core.windows.net/?comp=list"))
            for provider, url in checks:
                state = await _probe(url)
                if state:
                    found += 1
                    yield LogLine(f"{provider}: {n} exists ({state})", "stderr" if state == "public" else "stdout")
                    yield EntityOut("bucket", url, f"{provider}: {n}", {"provider": provider, "access": state})
                    yield EdgeOut("domain", d, "bucket", url, "possible_bucket")
        yield LogLine(f"{d}: {found} buckets found (names are guesses: confirm they belong to the target)")


# ---- networks -----------------------------------------------------------------------------------------------
@transform(id="asn_neighbours", name="AS number → BGP neighbours (RIPEstat)", input_types=["asn"], output_types=["asn"],
           passive=True, timeout=60,
           description="Networks this AS exchanges routes with (upstream providers and peers), strongest first.")
async def asn_neighbours(inputs, options):
    for e in inputs:
        m = re.fullmatch(r"(?:AS)?(\d{1,10})", e.value.strip().upper())
        if not m:
            raise ValueError(f"not an AS number: {e.value!r}")
        j = await fetch("https://stat.ripe.net/data/asn-neighbours/data.json", params={"resource": f"AS{m.group(1)}"})
        rows = ((j or {}).get("data") or {}).get("neighbours") or []
        rows = sorted((r for r in rows if isinstance(r, dict) and r.get("asn")), key=lambda r: -int(r.get("power") or 0))[:40]
        yield LogLine(f"AS{m.group(1)}: {len(rows)} neighbours shown")
        for r in rows:
            other = f"AS{int(r['asn'])}"
            yield EntityOut("asn", other, attrs={"relation": r.get("type")})
            yield EdgeOut("asn", e.value, "asn", other, "upstream" if r.get("type") == "left" else "peer" if r.get("type") == "right" else "neighbour")


def _rdap_networks(ent: dict) -> list[str]:
    out = []
    for n in ent.get("networks") or []:
        for c in n.get("cidr0_cidrs") or []:
            pfx, ln = c.get("v4prefix") or c.get("v6prefix"), c.get("length")
            if pfx and ln is not None:
                try:
                    out.append(str(ipaddress.ip_network(f"{pfx}/{ln}", strict=False)))
                except ValueError:
                    pass
        if not n.get("cidr0_cidrs") and n.get("startAddress") and n.get("endAddress"):
            try:
                out += [str(x) for x in ipaddress.summarize_address_range(ipaddress.ip_address(n["startAddress"]),
                                                                          ipaddress.ip_address(n["endAddress"]))][:8]
            except ValueError:
                pass
    return out


@transform(id="rir_org_search", name="Organization → networks (APNIC, LACNIC, AFRINIC)", input_types=["company"],
           output_types=["netblock"], passive=True, timeout=180,
           description="Searches the Asia-Pacific, Latin-American and African registries (RDAP) for organizations with "
                       "this name and lists their networks. Complements the ARIN/RIPE search. Best effort: registries "
                       "differ in what search they allow.")
async def rir_org_search(inputs, options):
    for e in inputs:
        name = e.value.strip()
        words = name_tokens(name)
        if not words:
            raise ValueError("organization name has no searchable words")
        for rir, base in RDAP_RIRS.items():
            try:
                j = await fetch(f"{base}/entities", params={"fn": f"{name}*"}, timeout=40, retries=1, ok_status=(200, 404))
            except FetchError as exc:
                yield LogLine(f"{rir}: {exc} (this registry may not support name search)", "stderr")
                continue
            ents = (j or {}).get("entitySearchResults") or []
            nets = 0
            for ent in ents[:50]:
                for cidr in _rdap_networks(ent):
                    nets += 1
                    yield EntityOut("netblock", cidr, attrs={"registry": rir, "handle": ent.get("handle")})
                    yield EdgeOut("company", name, "netblock", cidr, "owns_netblock")
            yield LogLine(f"{rir}: {len(ents)} matching organizations, {nets} networks")


# ---- CVE prioritisation (EPSS + CISA KEV) -------------------------------------------------------------------
CVE_RE = re.compile(r"CVE-\d{4}-\d{4,7}", re.I)
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
KEV_TTL = 86400  # refresh the catalog at most once a day


async def kev_catalog() -> dict[str, dict]:
    """CISA Known Exploited Vulnerabilities, cached in the plugin's data dir -> {CVE: {date, ransomware}}."""
    cache = plugin_data_dir("passive_intel") / "kev.json"
    if cache.exists() and time.time() - cache.stat().st_mtime < KEV_TTL:
        try:
            return json.loads(cache.read_text())
        except ValueError:
            pass
    data = await fetch(KEV_URL, timeout=60, max_bytes=16 * 1024 * 1024, retries=1)
    out = {}
    for v in (data or {}).get("vulnerabilities", []) if isinstance(data, dict) else []:
        cve = str(v.get("cveID", "")).upper()
        if CVE_RE.fullmatch(cve):
            out[cve] = {"date": v.get("dateAdded", ""),
                        "ransomware": str(v.get("knownRansomwareCampaignUse", "")).lower() == "known"}
    cache.write_text(json.dumps(out))
    return out


async def epss_scores(cves: list[str]) -> dict[str, float]:
    """EPSS probability (0..1) per CVE from FIRST.org, batched. Missing CVEs are simply absent."""
    scores: dict[str, float] = {}
    for start in range(0, len(cves), 100):
        batch = cves[start:start + 100]
        try:
            j = await fetch("https://api.first.org/data/v1/epss", params={"cve": ",".join(batch)}, timeout=40, retries=1)
        except FetchError:
            continue
        for row in (j or {}).get("data", []) if isinstance(j, dict) else []:
            try:
                scores[str(row["cve"]).upper()] = float(row["epss"])
            except (KeyError, TypeError, ValueError):
                continue
    return scores


@transform(id="cve_enrich", name="Prioritise CVEs (EPSS + CISA KEV)", input_types=["vulnerability"],
           output_types=["vulnerability"], passive=True, timeout=300,
           description="For each CVE: EPSS exploitation probability (FIRST.org) and whether it is on CISA's Known "
                       "Exploited Vulnerabilities list (and flagged for ransomware). Both keyless. Attack surface "
                       "then ranks findings by this, so the ones under active exploitation sort to the top.")
async def cve_enrich(inputs, options):
    cves = sorted({m.group(0).upper() for e in inputs if (m := CVE_RE.search(e.value))})
    if not cves:
        raise ValueError("no CVE-numbered vulnerabilities selected (this enriches CVEs; run scanners first)")
    kev, epss = await kev_catalog(), await epss_scores(cves)
    yield LogLine(f"{len(cves)} CVEs: KEV catalog {len(kev)} entries, EPSS scored {len(epss)}", "result")
    kevd = ransom = 0
    for e in inputs:
        m = CVE_RE.search(e.value)
        if not m:
            continue
        cve = m.group(0).upper()
        info = kev.get(cve)
        attrs: dict = {}
        if cve in epss:
            attrs["epss"] = round(epss[cve], 5)
            attrs["epss_pct"] = round(epss[cve] * 100, 1)
        if info:
            kevd += 1
            ransom += bool(info["ransomware"])
            attrs.update(kev=True, kev_date=info["date"], kev_ransomware=info["ransomware"])
        if attrs:
            yield EntityOut("vulnerability", e.value, attrs=attrs)
    yield LogLine(f"{kevd} on CISA KEV ({ransom} used in ransomware); highest-risk CVEs are flagged on Attack surface")


# ---- DNS history --------------------------------------------------------------------------------------------
@transform(id="dns_history", name="DNS history (past IP addresses)", input_types=["domain", "host"], output_types=["ip"],
           passive=True, timeout=90,
           description="IP addresses this name pointed to in the past, with first/last seen dates (AlienVault OTX passive DNS). "
                       "Old addresses can reveal the origin server behind a CDN.")
async def dns_history(inputs, options):
    for e in inputs:
        h = check_domain(e.value)
        kind = "domain" if e.type == "domain" else "hostname"
        j = await fetch(f"https://otx.alienvault.com/api/v1/indicators/{kind}/{h}/passive_dns", timeout=60)
        rows = [r for r in ((j or {}).get("passive_dns") or []) if isinstance(r, dict) and r.get("hostname", "").lower() == h
                and r.get("record_type") in ("A", "AAAA")]
        hist: dict[str, dict] = {}
        for r in rows:
            ip = str(r.get("address", ""))
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                continue
            cur = hist.setdefault(ip, {"ip": ip, "first": r.get("first"), "last": r.get("last")})
            cur["first"] = min(filter(None, [cur["first"], r.get("first")]), default=None)
            cur["last"] = max(filter(None, [cur["last"], r.get("last")]), default=None)
        items = sorted(hist.values(), key=lambda x: x.get("last") or "", reverse=True)[:60]
        yield LogLine(f"{h}: {len(items)} addresses seen")
        if items:
            yield EntityOut(e.type, h, attrs={"dns_history": items})
        for it in items:
            yield EntityOut("ip", it["ip"], attrs={"seen_for": h, "first_seen": it["first"], "last_seen": it["last"]})
            yield EdgeOut(e.type, h, "ip", it["ip"], "resolved_to_before")
