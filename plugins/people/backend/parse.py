"""Pure parsers for the people tools' output (no I/O, unit-tested with captured samples).

Each returns plain dicts; transforms.py turns them into entities. Tool versions differ, so every parser accepts
the shapes seen in the wild and ignores what it does not understand.
"""
import json
import re
from typing import Any

FOUND_LINE = re.compile(r"^\s*\[\+\]\s*([^:\[\]]{1,80}?):\s*(https?://\S+)\s*$")  # sherlock/maigret "[+] Site: url"
HOLEHE_LINE = re.compile(r"^\s*\[\+\]\s+([a-z0-9.-]+\.[a-z]{2,})(.*)$", re.I)
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}\b")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def strip_ansi(s: str) -> str:
    return ANSI.sub("", s)


def found_lines(lines: list[str]) -> list[dict[str, str]]:
    """'[+] GitHub: https://github.com/jdoe' lines (sherlock, and maigret's console output)."""
    out = []
    for ln in lines:
        m = FOUND_LINE.match(strip_ansi(ln))
        if m:
            out.append({"site": m.group(1).strip(), "url": m.group(2)})
    return out


def _as_list(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [x.strip().strip("'\"") for x in re.split(r"[,\n]", v.strip("[]")) if x.strip().strip("'\"")]
    if isinstance(v, list):
        return [str(x).strip().strip("'\"") for x in v if str(x).strip()]
    return [str(v)]


def maigret_report(data: Any) -> list[dict[str, Any]]:
    """maigret --json simple report: {site: {url_user, status: {status, ids: {...}}}}. Only claimed accounts."""
    out = []
    if not isinstance(data, dict):
        return out
    for site, d in data.items():
        if not isinstance(d, dict):
            continue
        st = d.get("status") if isinstance(d.get("status"), dict) else {}
        if st.get("status") not in (None, "Claimed"):
            continue
        url = d.get("url_user") or st.get("url")
        if not url:
            continue
        ids = st.get("ids") or d.get("ids_data") or {}
        info = {k: v for k, v in ids.items() if isinstance(k, str)} if isinstance(ids, dict) else {}
        tags = st.get("tags") or []
        out.append({"site": str(st.get("site_name") or site), "url": str(url), "ids": info,
                    "tags": [str(t) for t in tags] if isinstance(tags, list) else []})
    return out


def profile_facts(ids: dict[str, Any]) -> dict[str, list[str]]:
    """Pick people-relevant facts from a maigret profile's extracted ids."""
    facts: dict[str, list[str]] = {"person": [], "username": [], "url": [], "location": [], "email": []}
    for k, v in ids.items():
        key = k.lower()
        vals = _as_list(v)
        if key in {"fullname", "full_name", "name", "real_name", "display_name"}:
            facts["person"] += vals
        elif key in {"username", "usernames", "nickname", "login", "other_usernames", "screen_name"}:
            facts["username"] += vals
        elif key in {"links", "website", "blog", "homepage", "url"} or key.endswith("_url") and key != "image_url":
            facts["url"] += [x for x in vals if x.startswith(("http://", "https://"))]
        elif key in {"location", "country", "city"}:
            facts["location"] += vals
        elif "email" in key:
            facts["email"] += [x for x in vals if EMAIL.fullmatch(x)]
    return {k: list(dict.fromkeys(v))[:20] for k, v in facts.items()}


def holehe_lines(lines: list[str]) -> list[dict[str, str]]:
    """holehe --only-used: '[+] twitter.com' optionally followed by recovery hints ('/ +33 6 ** ** ** 12')."""
    out = []
    for ln in lines:
        m = HOLEHE_LINE.match(strip_ansi(ln))
        if m:
            extra = m.group(2).strip(" /")
            out.append({"site": m.group(1).lower(), "extra": extra[:200]})
    return out


def harvester_report(data: Any, stdout: list[str], domain: str) -> dict[str, list]:
    """theHarvester -f <name> JSON (keys vary by version) plus a regex sweep of its console output."""
    res: dict[str, set] = {"emails": set(), "hosts": set(), "people": set(), "urls": set()}
    if isinstance(data, dict):
        res["emails"] |= {e.lower() for e in _as_list(data.get("emails")) if EMAIL.fullmatch(e)}
        for h in _as_list(data.get("hosts")):
            res["hosts"].add(h.lower())
        for key in ("linkedin_people", "twitter_people", "people"):
            res["people"] |= set(_as_list(data.get(key)))
        res["urls"] |= {u for u in _as_list(data.get("interesting_urls")) if u.startswith(("http://", "https://"))}
    for ln in stdout:
        for e in EMAIL.findall(strip_ansi(ln)):
            res["emails"].add(e.lower())
    res["emails"] = {e for e in res["emails"] if e.endswith("@" + domain) or e.endswith("." + domain)}
    hosts = set()
    for h in res["hosts"]:
        name, _, ip = h.partition(":")
        if name == domain or name.endswith("." + domain):
            hosts.add((name, ip))
    return {"emails": sorted(res["emails"]), "hosts": sorted(hosts), "people": sorted(res["people"])[:200], "urls": sorted(res["urls"])[:200]}


def phoneinfoga_lines(lines: list[str]) -> dict[str, str]:
    """'Key: value' lines of `phoneinfoga scan -n`; keeps the useful keys."""
    keep = {"country": "country", "carrier": "carrier", "line type": "line_type", "e164": "e164", "international": "international",
            "local": "local", "raw local": "local", "country code": "country_code", "location": "location", "timezone": "timezone"}
    out: dict[str, str] = {}
    for ln in lines:
        k, sep, v = strip_ansi(ln).partition(":")
        k = k.strip(" -*\t").lower()
        if sep and k in keep and v.strip() and keep[k] not in out:
            out[keep[k]] = v.strip()[:120]
    return out


def load_json(text: str) -> Any:
    """JSON file content, or None if it is not JSON."""
    try:
        return json.loads(text)
    except ValueError:
        return None
