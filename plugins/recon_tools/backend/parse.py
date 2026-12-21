"""Parsers for the recon tools' output files and lines (pure, unit-tested)."""
import json
import re
from typing import Any

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
NAME = re.compile(r"(?<![a-z0-9_.-])((?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z]{2,63})(?![a-z0-9-])", re.I)


def names_under(lines: list[str], domain: str) -> list[str]:
    """Every host name under `domain` mentioned anywhere in the lines (subfinder/amass output formats vary)."""
    out = set()
    for ln in lines:
        for n in NAME.findall(ANSI.sub("", ln).lower()):
            if n.endswith("." + domain):
                out.add(n)
    return sorted(out)


def json_records(text: str) -> list[Any]:
    """A JSON array, a single object, or JSON lines -> list of objects."""
    text = text.strip()
    if not text:
        return []
    try:
        data = json.loads(text)
        return data if isinstance(data, list) else [data]
    except ValueError:
        pass
    out = []
    for ln in text.splitlines():
        ln = ln.strip().rstrip(",")
        if ln.startswith("{"):
            try:
                out.append(json.loads(ln))
            except ValueError:
                continue
    return out


def dnsrecon(records: list[Any], domain: str) -> dict[str, list]:
    """dnsrecon -j: [{type, name, address, target, exchange, strings...}]."""
    res: dict[str, set] = {"a": set(), "ns": set(), "mx": set(), "txt": set(), "srv": set(), "axfr": set()}
    for r in records:
        if not isinstance(r, dict):
            continue
        t = str(r.get("type", "")).upper()
        name = str(r.get("name") or r.get("target") or r.get("exchange") or "").lower().rstrip(".")
        addr = str(r.get("address", ""))
        if t in {"A", "AAAA"} and name:
            res["a"].add((name, addr))
        elif t == "NS":
            res["ns"].add((str(r.get("target") or name).lower().rstrip("."), addr))
        elif t == "MX":
            res["mx"].add((str(r.get("exchange") or name).lower().rstrip("."), addr))
        elif t in {"TXT", "SPF"}:
            res["txt"].add(str(r.get("strings") or r.get("text") or "")[:500])
        elif t == "SRV":
            res["srv"].add((str(r.get("target") or name).lower().rstrip("."), str(r.get("port", "")), addr))
        elif t == "INFO" and (str(r.get("zone_transfer", "")).lower() == "success"
                              or ("zone transfer" in json.dumps(r).lower() and "success" in json.dumps(r).lower())):
            res["axfr"].add(str(r.get("ns_server") or r.get("Description") or "zone transfer allowed"))
    return {k: sorted(v) for k, v in res.items()}


def whatweb(records: list[Any]) -> list[dict[str, Any]]:
    """whatweb --log-json: [{target, http_status, plugins: {Name: {version: [...], string: [...]}}}]."""
    out = []
    for r in records:
        if not isinstance(r, dict) or not r.get("target"):
            continue
        plugins = r.get("plugins") or {}
        tech, title, ips = [], "", []
        for name, d in plugins.items():
            d = d if isinstance(d, dict) else {}
            if name == "Title":
                title = (d.get("string") or [""])[0]
            elif name == "IP":
                ips = [str(x) for x in d.get("string") or []]
            elif name in {"Country", "HTTPServer", "UncommonHeaders", "RedirectLocation", "Email", "Cookies", "HttpOnly"}:
                if name == "HTTPServer":
                    tech += [str(x) for x in d.get("string") or []]
            else:
                ver = (d.get("version") or [""])[0]
                tech.append(f"{name} {ver}".strip())
        out.append({"url": str(r["target"]), "status": r.get("http_status"), "title": str(title)[:200], "tech": tech[:40], "ips": ips})
    return out


def httpx(records: list[Any]) -> list[dict[str, Any]]:
    """httpx -json lines (field names differ between versions)."""
    out = []
    for r in records:
        if not isinstance(r, dict) or not r.get("url"):
            continue
        tech = r.get("tech") or r.get("technologies") or []
        ws = r.get("webserver") or r.get("web-server") or ""
        out.append({"url": str(r["url"]), "status": r.get("status_code") or r.get("status-code"), "title": str(r.get("title") or "")[:200],
                    "tech": [str(t) for t in tech][:40] + ([str(ws)] if ws else []),
                    "ips": [str(x) for x in (r.get("a") or ([r["host"]] if r.get("host") else []))][:10]})
    return out


def gowitness_result(text: str, url: str) -> dict:
    """gowitness 3.x --write-jsonl: the last record for `url` -> title, status, final_url (or error)."""
    out: dict = {}
    for line in text.splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, dict) or r.get("url") not in (url, url.rstrip("/"), url + "/"):
            continue
        out = {"title": str(r.get("title") or "")[:300], "status": r.get("response_code") or None,
               "final_url": str(r.get("final_url") or "")}
        if r.get("failed"):
            out["error"] = str(r.get("failed_reason") or "failed")[:300]
        out = {k: v for k, v in out.items() if v not in ("", None)}
    return out
