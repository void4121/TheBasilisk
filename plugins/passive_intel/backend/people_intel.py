"""People / due-diligence transforms, round two (ADR 0020). Imports ONLY app.sdk + own files.

OpenCorporates and OpenSanctions are KEY-GATED on purpose: both are key-only APIs and OpenSanctions' free tier
excludes commercial/client OSINT (and its /search is billed per request), so neither runs unless the analyst has
added their own key and accepts the cost/eligibility. likely_emails is pure local computation (guesses, no probing).
"""
import re

from app.sdk import EdgeOut, EntityOut, FetchError, LogLine, fetch, get_secret, transform

from . import dns
from .common import check_domain

__all__ = ["opencorporates", "opensanctions", "likely_emails"]


def email_patterns(name: str, domain: str) -> list[tuple[str, str]]:
    """Common corporate address patterns for a person's name at a domain. Pure; returns (address, pattern)."""
    toks = [t for t in re.findall(r"[a-z]+", name.lower()) if len(t) > 0]
    if not toks:
        return []
    first, last = toks[0], toks[-1]
    fi, li = first[0], last[0]
    locals_: list[tuple[str, str]] = [(first, "first")]
    if last != first:
        locals_ += [(f"{first}.{last}", "first.last"), (f"{first}{last}", "firstlast"), (f"{fi}{last}", "flast"),
                    (f"{first}_{last}", "first_last"), (f"{first}{li}", "firstl"), (f"{fi}.{last}", "f.last"),
                    (f"{last}.{first}", "last.first"), (f"{last}{fi}", "lastf")]
    seen, out = set(), []
    for local, pat in locals_:
        if local not in seen:
            seen.add(local)
            out.append((f"{local}@{domain}", pat))
    return out


@transform(id="opencorporates", name="Company registry (OpenCorporates)", input_types=["person", "company"],
           output_types=["company", "url"], passive=True, timeout=120,
           description="Officer/director roles (for a person) or matching registered companies (for an organization) "
                       "from OpenCorporates. NEEDS a paid OpenCorporates API token (Plugins & API keys → Passive "
                       "intel); the API is key-only. Without one, use the search launcher on the Subjects page.")
async def opencorporates(inputs, options):
    token = get_secret("opencorporates_token")
    if not token:
        raise ValueError("OpenCorporates needs an API token (paid plan): add it in Plugins & API keys → Passive intel, "
                         "or use the OpenCorporates launcher on the Subjects page.")
    base = "https://api.opencorporates.com/v0.4"
    for e in inputs:
        name = e.value.strip()[:150]
        try:
            if e.type == "person":
                j = await fetch(f"{base}/officers/search", params={"q": name, "api_token": token, "per_page": "30"}, timeout=40)
                offs = ((j or {}).get("results") or {}).get("officers") or []
                yield LogLine(f"{name}: {len(offs)} officer/director records")
                for o in offs:
                    off = (o or {}).get("officer") or {}
                    co = off.get("company") or {}
                    cname = str(co.get("name") or "").strip()
                    if not cname:
                        continue
                    yield EntityOut("company", cname, attrs={"jurisdiction": co.get("jurisdiction_code"),
                                    "company_number": co.get("company_number"), "role": off.get("position"),
                                    "opencorporates": off.get("opencorporates_url") or co.get("opencorporates_url")})
                    yield EdgeOut("person", e.value, "company", cname, "officer_of")
            else:
                j = await fetch(f"{base}/companies/search", params={"q": name, "api_token": token, "per_page": "30"}, timeout=40)
                cos = ((j or {}).get("results") or {}).get("companies") or []
                yield LogLine(f"{name}: {len(cos)} matching registered companies")
                for c in cos:
                    co = (c or {}).get("company") or {}
                    url = str(co.get("opencorporates_url") or "")
                    if not url:
                        continue
                    label = f"{co.get('name')} ({co.get('jurisdiction_code')}, {co.get('company_number')})"
                    yield EntityOut("url", url, label, attrs={"jurisdiction": co.get("jurisdiction_code"),
                                    "company_number": co.get("company_number"),
                                    "status": "inactive" if co.get("inactive") else "active",
                                    "incorporation_date": co.get("incorporation_date")})
                    yield EdgeOut("company", e.value, "url", url, "company_record")
        except FetchError as exc:
            if exc.status in (401, 403):
                raise ValueError("OpenCorporates rejected the API token (check it / your plan's quota).") from exc
            yield LogLine(f"{name}: OpenCorporates error: {exc}", "stderr")


@transform(id="opensanctions", name="Sanctions & PEP screening (OpenSanctions)", input_types=["person", "company"],
           output_types=["url"], passive=True, timeout=120,
           description="Searches OpenSanctions (sanctions lists, politically exposed persons, watchlists) for the name "
                       "and links each possible match as a LEAD to verify - namesakes are common. NEEDS an "
                       "OpenSanctions API key; their free tier is for non-commercial / public-interest use only and "
                       "/search is billed per request, so check eligibility and cost before using it.")
async def opensanctions(inputs, options):
    key = get_secret("opensanctions_api_key")
    if not key:
        raise ValueError("OpenSanctions needs an API key (see their terms: free tier is non-commercial only, /search "
                         "is paid). Add it in Plugins & API keys → Passive intel, or use the launcher on Subjects.")
    for e in inputs:
        name = e.value.strip()[:200]
        try:
            j = await fetch("https://api.opensanctions.org/search/default", params={"q": name, "limit": "10"},
                            headers={"Authorization": f"ApiKey {key}"}, timeout=40)
        except FetchError as exc:
            if exc.status in (401, 403):
                raise ValueError("OpenSanctions rejected the key (check it / your plan).") from exc
            yield LogLine(f"{name}: OpenSanctions error: {exc}", "stderr")
            continue
        results = (j or {}).get("results") or []
        yield LogLine(f"{name}: {len(results)} possible matches (LEADS - namesakes are common, verify each)", "result")
        for r in results:
            rid = str((r or {}).get("id") or "")
            if not rid:
                continue
            props = r.get("properties") or {}
            topics = props.get("topics") or []
            topics = ", ".join(topics) if isinstance(topics, list) else str(topics)
            url = f"https://www.opensanctions.org/entities/{rid}/"
            label = str(r.get("caption") or rid) + (f" — {topics}" if topics else "")
            yield EntityOut("url", url, label[:300], attrs={"schema": r.get("schema"), "topics": topics,
                            "datasets": ", ".join((r.get("datasets") or [])[:5]), "match_score": r.get("score")})
            yield EdgeOut(e.type, e.value, "url", url, "possible_sanctions_match")


@transform(id="likely_emails", name="Likely email addresses (person + domain)", input_types=["person", "domain", "company"],
           output_types=["email"], passive=True, timeout=60,
           description="Guesses an employee's likely email addresses from their name and a domain using common "
                       "patterns (first.last@, flast@...). Select a person AND a domain together (or add a 'domain' "
                       "option). These are GUESSES to verify - mailboxes are not probed. Checks the domain has MX.")
async def likely_emails(inputs, options):
    persons = [e for e in inputs if e.type == "person"]
    domains = [check_domain(e.value) for e in inputs if e.type == "domain"]
    opt = str((options or {}).get("domain") or "").strip()
    if opt:
        domains.append(check_domain(opt))
    domains = list(dict.fromkeys(domains))
    if not persons or not domains:
        raise ValueError("select a person and a domain together (or add a 'domain' option)")
    for dom in domains:
        prof = await dns.dns_profile(dom)
        has_mx = bool(prof.get("MX"))
        if not has_mx:
            yield LogLine(f"{dom}: no MX records - it may not receive mail", "stderr")
        for p in persons:
            cands = email_patterns(p.value, dom)
            yield LogLine(f"{p.value} @ {dom}: {len(cands)} candidate addresses (guesses)")
            for addr, pat in cands:
                yield EntityOut("email", addr, attrs={"source_hint": f"guess: {pat}@{dom}", "mx": has_mx, "confidence": "guess"})
                yield EdgeOut("person", p.value, "email", addr, "possible_email")
