"""Parsers for the vulnerability scanners' output (pure, unit-tested). Field names differ between versions, so
every parser is defensive: it keeps what it recognises and ignores the rest."""
import json
import re
from typing import Any

SEV_ORDER = ["info", "low", "medium", "high", "critical"]
TESTSSL_ORDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
CVE = re.compile(r"CVE-\d{4}-\d{4,7}", re.I)


def severities_at_least(level: str, order: list[str]) -> list[str]:
    """['medium','high','critical'] for level='medium'. Unknown level -> the whole order."""
    lvl = (level or "").strip().lower() if order is SEV_ORDER else (level or "").strip().upper()
    return order[order.index(lvl):] if lvl in order else list(order)


def json_lines(text: str) -> list[dict]:
    """JSONL (one object per line) OR a JSON array -> list of dicts."""
    text = text.strip()
    if not text:
        return []
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return [r for r in data if isinstance(r, dict)]
        if isinstance(data, dict):
            return [data]
    except ValueError:
        pass
    out = []
    for ln in text.splitlines():
        ln = ln.strip().rstrip(",")
        if ln.startswith("{"):
            try:
                r = json.loads(ln)
                if isinstance(r, dict):
                    out.append(r)
            except ValueError:
                continue
    return out


def _cve_in(*values: object) -> str | None:
    for v in values:
        m = CVE.search(str(v or ""))
        if m:
            return m.group(0).upper()
    return None


def nuclei(text: str, keep: list[str]) -> list[dict]:
    """nuclei -jsonl: one finding per line. Returns {value, label, severity, cve, template, matched_at, host, tags}.

    `value` is the CVE if the template has one (so it merges with InternetDB CVEs and can be EPSS/KEV-enriched),
    otherwise the template id. Only findings whose severity is in `keep` are returned."""
    out = []
    for r in json_lines(text):
        info = r.get("info") if isinstance(r.get("info"), dict) else {}
        sev = str(info.get("severity") or "").lower()
        if keep and sev not in keep:
            continue
        template = str(r.get("template-id") or r.get("templateID") or r.get("template") or "")
        cls = info.get("classification") if isinstance(info.get("classification"), dict) else {}
        cve = _cve_in(*(cls.get("cve-id") or []), template, r.get("matched-at"))
        tags = info.get("tags")
        out.append({
            "value": cve or template or "nuclei-finding",
            "label": str(info.get("name") or template or "")[:300],
            "severity": sev, "cve": cve, "template": template,
            "matched_at": str(r.get("matched-at") or r.get("matched") or r.get("host") or "")[:500],
            "host": str(r.get("host") or "")[:300],
            "tags": ", ".join(tags) if isinstance(tags, list) else str(tags or ""),
        })
    return out


def _walk_hosts(data: Any) -> list[dict]:
    """nikto JSON is a host object, or a list of them, or {host, vulnerabilities:[...]}. Collect host dicts."""
    if isinstance(data, list):
        return [h for h in data if isinstance(h, dict)]
    return [data] if isinstance(data, dict) else []


def nikto(text: str) -> list[dict]:
    """nikto -Format json: per-host vulnerabilities. Returns {value, label, method, url, osvdb}."""
    text = text.strip()
    try:
        data = json.loads(text) if text else []
    except ValueError:
        data = json_lines(text)
    out = []
    for host in _walk_hosts(data):
        hostname = str(host.get("host") or host.get("ip") or "")
        for v in host.get("vulnerabilities") or []:
            if not isinstance(v, dict):
                continue
            vid = str(v.get("id") or v.get("OSVDB") or v.get("osvdb") or "").strip()
            msg = str(v.get("msg") or v.get("message") or "").strip()
            if not msg and not vid:
                continue
            out.append({
                "value": f"nikto-{vid}" if vid and vid != "0" else (msg[:80] or "nikto-finding"),
                "label": msg[:300] or vid, "method": str(v.get("method") or "GET"),
                "url": str(v.get("url") or "")[:500], "osvdb": vid, "host": hostname[:300],
            })
    return out


def testssl(text: str, keep: list[str]) -> list[dict]:
    """testssl.sh --jsonfile (flat): [{id, severity, finding, cve, cwe, ip, port}]. Keeps severities in `keep`.

    `value` is the CVE if the row names one, else the testssl id. Returns {value, label, severity, cve, id}."""
    out = []
    for r in json_lines(text):
        sev = str(r.get("severity") or "").upper()
        if keep and sev not in keep:
            continue
        tid = str(r.get("id") or "").strip()
        cve = _cve_in(r.get("cve"), tid)
        finding = str(r.get("finding") or "").strip()
        out.append({
            "value": cve or (f"testssl-{tid}" if tid else "testssl-finding"),
            "label": (f"{tid}: {finding}" if tid else finding)[:300] or tid,
            "severity": sev.lower(), "cve": cve, "id": tid,
        })
    return out


def searchsploit(text: str, limit: int = 60) -> list[dict]:
    """searchsploit --json -> candidate exploits [{title, source, ref, url, path, type, platform}]."""
    try:
        data = json.loads(text)
    except ValueError:
        return []
    rows = []
    for key in ("RESULTS_EXPLOIT", "RESULTS_SHELLCODE"):
        for r in (data.get(key) or []) if isinstance(data, dict) else []:
            if not isinstance(r, dict):
                continue
            edb = str(r.get("EDB-ID") or r.get("edb-id") or r.get("id") or "").strip()
            rows.append({
                "title": str(r.get("Title") or r.get("title") or "")[:300],
                "source": "Exploit-DB" + (" (shellcode)" if key == "RESULTS_SHELLCODE" else ""),
                "ref": f"EDB-{edb}" if edb else "",
                "url": f"https://www.exploit-db.com/exploits/{edb}" if edb.isdigit() else "",
                "path": str(r.get("Path") or r.get("path") or "")[:500],
                "type": str(r.get("Type") or r.get("type") or ""),
                "platform": str(r.get("Platform") or r.get("platform") or ""),
            })
    return rows[:limit]
