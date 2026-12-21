"""Breach & ransomware intel (ADR 0018): is an organization listed by ransomware / extortion trackers?

Searches the free, keyless APIs of ransomware.live (v2) and RansomLook. Both are trackers: they record what
extortion groups post. We store their metadata (victim, group, dates, country, sector, a link to the tracker's
page) as a `breach` entity, linked to the searched domain/company and to a `threat_actor` for the group. Leak-site
addresses, post texts, magnet links and leaked data are never fetched or stored.

A keyword search returns every post that mentions the word, so each claim carries `match`:
  domain = the post names the domain itself (strong);  exact = the post title is exactly the organization's name;
  name = the name only appears in a longer title (weak: check it!).
"""
import re
from urllib.parse import quote

from app.sdk import EdgeOut, EntityOut, FetchError, LogLine, fetch, get_setting, transform

from . import parse

LIVE = "https://api.ransomware.live/v2"
LOOK = "https://www.ransomlook.io/api"
GROUP = re.compile(r"^[a-z0-9][a-z0-9._ -]{0,62}$", re.I)


async def _search(kind: str, value: str):
    term = parse.search_term(kind, value)
    if len(term) < 3:
        yield LogLine(f"{value}: search word {term!r} is too short to search for")
        return
    claims: list[dict] = []
    if get_setting("use_ransomware_live"):
        try:
            rows = await fetch(f"{LIVE}/searchvictims/{quote(term, safe='')}", ok_status=(200, 404), timeout=40)
            found = parse.ransomware_live(rows, kind, value)
            yield LogLine(f"ransomware.live: {len(rows) if isinstance(rows, list) else 0} posts mention {term!r}, {len(found)} match")
            claims += found
        except FetchError as exc:
            yield LogLine(f"ransomware.live: {exc}", "stderr")
    if get_setting("use_ransomlook"):
        try:
            data = await fetch(f"{LOOK}/search", params={"q": term}, ok_status=(200, 404), timeout=40)
            found = parse.ransomlook(data, kind, value)
            posts = data.get("posts") if isinstance(data, dict) else None
            yield LogLine(f"RansomLook: {len(posts) if isinstance(posts, list) else 0} posts mention {term!r}, {len(found)} match")
            claims += found
        except FetchError as exc:
            yield LogLine(f"RansomLook: {exc}", "stderr")
    if not get_setting("include_name_only"):
        claims = [c for c in claims if c["match"] == "domain"]
    yield claims


@transform(id="ransomware_claims", name="Ransomware / extortion claims", input_types=["domain", "company"],
           output_types=["breach", "threat_actor"], passive=True, timeout=120,
           description="Searches ransomware.live and RansomLook for posts naming this organization. Each claim becomes a "
                       "breach (victim, group, date, country, sector, tracker link) linked to the group. 'match' says how "
                       "sure it is: domain > exact name > name only. Leak sites are never contacted.")
async def ransomware_claims(inputs, options):
    for e in inputs:
        claims: list[dict] = []
        async for item in _search(e.type, e.value):
            if isinstance(item, list):
                claims = item
            else:
                yield item
        merged = parse.merge_claims(claims)
        yield LogLine(f"{e.value}: {len(merged)} claim(s)" + (" - none listed by these trackers" if not merged else ""))
        for key, attrs in merged.items():
            label = f"{attrs['victim']} - {attrs['group']}" + (f" ({attrs['discovered']})" if attrs.get("discovered") else "")
            yield EntityOut("breach", key, label, attrs)
            yield EdgeOut(e.type, e.value, "breach", key, "listed_victim" if attrs["match"] != "name" else "name_matches_victim")
            yield EntityOut("threat_actor", attrs["group"].lower())
            yield EdgeOut("breach", key, "threat_actor", attrs["group"].lower(), "claimed_by")


@transform(id="group_profile", name="Ransomware group profile", input_types=["threat_actor"], output_types=["threat_actor"],
           passive=True, timeout=60,
           description="Description, first seen, aliases and public research links for a ransomware / extortion group "
                       "(ransomware.live + RansomLook). Contact channels and leak-site addresses are not stored.")
async def group_profile(inputs, options):
    for e in inputs:
        name = e.value.strip().lower()
        if not GROUP.match(name):
            yield LogLine(f"{e.value!r} does not look like a group name", "stderr")
            continue
        live = look = None
        try:
            live = await fetch(f"{LIVE}/group/{quote(name, safe='')}", ok_status=(200, 404), timeout=40)
        except FetchError as exc:
            yield LogLine(f"ransomware.live: {exc}", "stderr")
        try:
            look = await fetch(f"{LOOK}/group/{quote(name, safe='')}", ok_status=(200, 404), timeout=40)
        except FetchError as exc:
            yield LogLine(f"RansomLook: {exc}", "stderr")
        attrs = parse.group_profile(live, look)
        yield LogLine(f"{name}: {', '.join(attrs) or 'no profile found'}")
        if attrs:
            yield EntityOut("threat_actor", name, attrs=attrs)
