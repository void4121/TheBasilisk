"""Pure helpers: turn tracker API answers into victim-claim records (testable without the network).

Only metadata is kept: victim name, group, dates, country, sector, the tracker's own page. Leak-site URLs
(claim_url, onion locations), post descriptions (they can contain archive passwords), magnet links and
screenshots of leak pages are dropped on purpose.
"""
import re
from typing import Any
from urllib.parse import quote

SUFFIXES = re.compile(r"[,.]?\s+(inc|incorporated|llc|l\.l\.c|ltd|limited|gmbh|ag|sa|s\.a|sas|srl|bv|b\.v|plc|corp|corporation|co|company|pty|oy|ab|as|spa|s\.p\.a)\.?$", re.I)
TWO_PART = {"co", "com", "org", "net", "ac", "gov", "edu", "ltd", "plc"}


def domain_label(domain: str) -> str:
    """The name part of a registrable domain: acme.com -> acme, shop.acme.co.uk -> acme."""
    parts = domain.lower().strip(".").split(".")
    if len(parts) >= 3 and parts[-2] in TWO_PART and len(parts[-1]) == 2:
        return parts[-3]
    return parts[-2] if len(parts) >= 2 else parts[0]


def org_name(name: str) -> str:
    """Company name without legal suffixes, lower case: 'Acme Widgets, Inc.' -> 'acme widgets'."""
    n = name.strip().lower()
    for _ in range(2):
        n = SUFFIXES.sub("", n).strip(" ,.")
    return re.sub(r"\s+", " ", n)


def _words(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", text.lower()) + " "


def match(kind: str, value: str, title: str, website: str = "") -> str:
    """How a claim matches the searched entity, strongest first: 'domain' (the post names the domain), 'exact' (the
    post title IS the organization's name), 'name' (the name appears in a longer title) or '' (no match)."""
    title_l, site = title.lower(), website.lower()
    if kind == "domain":
        d = value.lower().strip(".")
        if d and (d in site or d in title_l):
            return "domain"
        label = domain_label(d)
        if len(label) < 4:
            return ""
        # "acme" as a word, or a long label written with spaces: acmewidgets.com ~ "Acme Widgets Pty"
        compact = re.sub(r"[^a-z0-9]+", "", title_l)
        return "name" if f" {label} " in _words(title) or (len(label) >= 6 and label in compact) else ""
    name = org_name(value)
    if not name or len(name) < 3:
        return ""
    if _words(org_name(title)).strip() == _words(name).strip():
        return "exact"
    return "name" if f" {_words(name).strip()} " in _words(title) else ""


def search_term(kind: str, value: str) -> str:
    return domain_label(value) if kind == "domain" else org_name(value)


def _date(v: Any) -> str:
    return str(v or "")[:10]


def _numbers(d: Any) -> dict:
    """Infostealer statistics: numbers only (counts of employees/users with stolen credentials)."""
    if not isinstance(d, dict):
        return {}
    return {k: v for k, v in d.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}


def ransomware_live(rows: Any, kind: str, value: str) -> list[dict]:
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        victim, group = str(r.get("victim") or r.get("post_title") or "").strip(), str(r.get("group") or r.get("group_name") or "").strip()
        if not victim or not group:
            continue
        how = match(kind, value, victim, str(r.get("domain") or r.get("website") or ""))
        if not how:
            continue
        tracker = str(r.get("url") or "")
        out.append({"victim": victim, "group": group, "match": how, "discovered": _date(r.get("discovered")),
                    "attack_date": _date(r.get("attackdate")), "country": str(r.get("country") or ""),
                    "sector": str(r.get("activity") or ""), "website": str(r.get("domain") or r.get("website") or ""),
                    "infostealer": _numbers(r.get("infostealer")), "source": "ransomware.live",
                    "tracker_url": tracker if tracker.startswith("https://www.ransomware.live/") else ""})
    return out


def ransomlook(data: Any, kind: str, value: str) -> list[dict]:
    posts = data.get("posts") if isinstance(data, dict) else data
    out = []
    for p in posts if isinstance(posts, list) else []:
        if not isinstance(p, dict) or p.get("private"):
            continue
        victim, group = str(p.get("post_title") or "").strip(), str(p.get("group_name") or "").strip()
        how = match(kind, value, victim) if victim and group else ""
        if not how:
            continue
        link = str(p.get("link") or "")
        page = (f"https://www.ransomlook.io{link}" if link.startswith("/post/") and ".onion" not in link
                else f"https://www.ransomlook.io/group/{quote(group, safe='')}")   # no post page: the group's page
        out.append({"victim": victim, "group": group, "match": how, "discovered": _date(p.get("discovered")),
                    "source": "ransomlook.io", "tracker_url": page})
    return out


STRENGTH = {"domain": 3, "exact": 2, "name": 1}


def claim_key(c: dict) -> str:
    """Same claim seen by two trackers -> same entity value (trackers differ in case: 'Spirals' / 'spirals')."""
    return f"{c['victim']} [{c['group'].lower()}]"


def merge_claims(claims: list[dict]) -> dict[str, dict]:
    merged: dict[str, dict] = {}
    keys: dict[str, str] = {}   # casefolded key -> the first spelling seen
    for c in claims:
        key = keys.setdefault(claim_key(c).casefold(), claim_key(c))
        m = merged.setdefault(key, {"kind": "ransomware claim", "victim": c["victim"], "group": c["group"].lower(), "match": c["match"],
                                    "sources": [], "tracker_urls": []})
        if STRENGTH[c["match"]] > STRENGTH[m["match"]]:
            m["match"] = c["match"]
        m["sources"] = sorted(set(m["sources"]) | {c["source"]})
        if c.get("tracker_url") and c["tracker_url"] not in m["tracker_urls"]:
            m["tracker_urls"].append(c["tracker_url"])
        for k in ("discovered", "attack_date", "country", "sector", "website"):
            if c.get(k) and not m.get(k):
                m[k] = c[k]
        if c.get("infostealer"):
            m["infostealer"] = c["infostealer"]
    return merged


def group_profile(live: Any, look: Any) -> dict:
    """Public profile of a group. Leak-site locations, contact channels (tox, jabber, ...) and PGP keys are dropped."""
    out: dict = {}
    if isinstance(live, list):
        live = live[0] if live else {}
    if isinstance(live, dict):
        if live.get("description"):
            out["description"] = str(live["description"])[:2000]
        if live.get("added_date"):
            out["first_seen"] = _date(live["added_date"])
        if live.get("altname") not in (None, "", "None"):
            out["also_known_as"] = str(live["altname"])[:200]
        if str(live.get("url", "")).startswith("https://www.ransomware.live/"):
            out["ransomware_live"] = live["url"]
    if isinstance(look, list):
        look = look[0] if look else {}
    if isinstance(look, dict):
        if str(look.get("raas", "")).lower() == "true":
            out["raas"] = True
        refs = look.get("profile")
        if isinstance(refs, list):
            out["references"] = [r for r in refs if isinstance(r, str) and r.startswith("https://") and ".onion" not in r][:20]
        if look.get("meta") and "description" not in out:
            out["description"] = str(look["meta"])[:2000]
    return out
