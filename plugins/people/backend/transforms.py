"""People OSINT plugin: usernames, emails, phones, people. Imports ONLY app.sdk and its own files.

Every transform here is passive towards the person: the tools query third-party sites (social networks, search
engines, Gravatar, HIBP), never a target's own systems. Inputs are validated before they reach argv.
"""
import hashlib
import re
import tempfile
from pathlib import Path

from app.sdk import EdgeOut, EntityOut, FetchError, LogLine, ProcessError, current_run, fetch, get_secret, get_setting, plugin_data_dir, \
    run_process, transform

from . import parse
from .offline import check_domain, check_email, check_username, e164, phone_country, username_guesses

PLUGIN_ID = "people"
MAX_LOG_KEEP = 5000


def _int(key: str, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(get_setting(key) or default)))
    except (TypeError, ValueError):
        return default


def _workdir(tool: str) -> Path:
    """Fresh folder for one run's output files under data/plugins/people/<tool>/case_<id>/."""
    ctx = current_run()
    base = plugin_data_dir(PLUGIN_ID) / tool / f"case_{ctx.case_id}"
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"job{ctx.job_id}-", dir=base))


async def _tool(argv: list[str], lines: list[str], cwd: Path | None = None, ok_codes: tuple[int, ...] = (0,)):
    """Run one program, stream its output, keep the lines in `lines`. Raises if it fails."""
    yield LogLine("$ " + " ".join(argv))
    proc = run_process(argv, allow={argv[0]}, cwd=str(cwd) if cwd else None)
    async for ln in proc:
        if len(lines) < MAX_LOG_KEEP:
            lines.append(ln.text)
        yield ln
    if proc.returncode not in ok_codes:
        raise RuntimeError(f"{argv[0]} exited with code {proc.returncode} (see output)")


def _account(owner_type: str, owner: str, site: str, url: str | None, attrs: dict) -> list:
    """An `account` entity (value = profile URL, or 'site: owner' when there is none) linked to its owner."""
    value = url or f"{site}: {owner}"
    return [EntityOut("account", value, f"{site}", {"site": site, **attrs}),
            EdgeOut(owner_type, owner, "account", value, "has_account")]


def _facts(account: str, facts: dict[str, list[str]]) -> list:
    out: list = []
    for t in ("person", "username", "url", "location", "email"):
        for v in facts.get(t, []):
            if t == "username":
                try:
                    v = check_username(v)
                except ValueError:
                    continue
            out += [EntityOut(t, v), EdgeOut("account", account, t, v, "mentions")]
    return out


# ---- usernames ----------------------------------------------------------------------------------------------
@transform(id="maigret", name="Username → accounts (maigret)", input_types=["username"], output_types=["account", "person", "url"],
           passive=True, timeout=3600,
           description="Searches ~500 popular sites (setting: up to all ~3000) for accounts with this username and "
                       "extracts profile details (real name, links, other usernames). Needs maigret (Profile → Tools).")
async def maigret(inputs, options):
    top = _int("maigret_top_sites", 500, 10, 5000)
    for e in inputs:
        user = check_username(e.value)
        out_dir, lines = _workdir("maigret"), []
        scope = ["-a"] if get_setting("maigret_all_sites") else ["--top-sites", str(top)]
        argv = ["maigret", user, "--json", "simple", "--folderoutput", str(out_dir), "--no-progressbar", "--no-color",
                "--timeout", "20", *scope]
        async for ln in _tool(argv, lines, cwd=out_dir):
            yield ln
        found: dict[str, dict] = {}
        for f in out_dir.glob("*.json"):
            for acc in parse.maigret_report(parse.load_json(f.read_text(encoding="utf-8", errors="replace"))):
                found[acc["url"]] = acc
        for acc in parse.found_lines(lines):
            found.setdefault(acc["url"], {**acc, "ids": {}, "tags": []})
        yield LogLine(f"{user}: {len(found)} accounts")
        for acc in found.values():
            for item in _account("username", user, acc["site"], acc["url"], {"tags": acc.get("tags", []), "found_by": "maigret"}):
                yield item
            for item in _facts(acc["url"], parse.profile_facts(acc.get("ids") or {})):
                yield item


@transform(id="sherlock", name="Username → accounts (sherlock)", input_types=["username"], output_types=["account"],
           passive=True, timeout=1800,
           description="Checks ~400 sites for accounts with this username. Faster than maigret, no profile details. "
                       "Needs sherlock (Profile → Tools).")
async def sherlock(inputs, options):
    for e in inputs:
        user = check_username(e.value)
        out_dir, lines = _workdir("sherlock"), []
        async for ln in _tool(["sherlock", user, "--print-found", "--no-color", "--timeout", "15"], lines, cwd=out_dir):
            yield ln
        found = {a["url"]: a for a in parse.found_lines(lines)}
        yield LogLine(f"{user}: {len(found)} accounts")
        for acc in found.values():
            for item in _account("username", user, acc["site"], acc["url"], {"found_by": "sherlock"}):
                yield item


# ---- emails -------------------------------------------------------------------------------------------------
@transform(id="holehe", name="Email → registered sites (holehe)", input_types=["email"], output_types=["account"],
           passive=True, timeout=900,
           description="Finds sites where this email has an account by asking their sign-up / password-reset forms "
                       "(the person is not notified). Needs holehe (Profile → Tools).")
async def holehe(inputs, options):
    for e in inputs:
        email = check_email(e.value)
        out_dir, lines = _workdir("holehe"), []
        async for ln in _tool(["holehe", "--only-used", "--no-color", "--no-clear", email], lines, cwd=out_dir):
            yield ln
        sites = parse.holehe_lines(lines)
        yield LogLine(f"{email}: registered on {len(sites)} sites")
        for s in sites:
            attrs = {"found_by": "holehe", **({"recovery_hint": s["extra"]} if s["extra"] else {})}
            for item in _account("email", email, s["site"], None, attrs):
                yield item


@transform(id="email_profile", name="Email → username, domain, Gravatar profile", input_types=["email"],
           output_types=["username", "domain", "person", "location", "account", "url"], passive=True, timeout=120,
           description="Splits the address into a likely username and its domain, and looks up a public Gravatar "
                       "profile (name, location, linked accounts). No key needed.")
async def email_profile(inputs, options):
    for e in inputs:
        email = check_email(e.value)
        local, _, domain = email.partition("@")
        user = local.split("+")[0]
        try:
            user = check_username(user)
            yield EntityOut("username", user)
            yield EdgeOut("email", email, "username", user, "local_part")
        except ValueError:
            pass
        yield EntityOut("domain", domain)
        yield EdgeOut("email", email, "domain", domain, "belongs_to")
        digest = hashlib.sha256(email.encode()).hexdigest()
        try:
            prof = await fetch(f"https://api.gravatar.com/v3/profiles/{digest}", ok_status=(200, 404))
        except FetchError as exc:
            yield LogLine(f"Gravatar: {exc}", "stderr")
            continue
        if not prof:
            yield LogLine(f"{email}: no Gravatar profile")
            continue
        yield LogLine(f"{email}: Gravatar profile found")
        if prof.get("display_name"):
            yield EntityOut("person", prof["display_name"])
            yield EdgeOut("email", email, "person", prof["display_name"], "gravatar_name")
        if prof.get("location"):
            yield EntityOut("location", prof["location"])
            yield EdgeOut("email", email, "location", prof["location"], "gravatar_location")
        if prof.get("profile_url"):
            for item in _account("email", email, "Gravatar", prof["profile_url"], {"found_by": "gravatar"}):
                yield item
        for acc in prof.get("verified_accounts") or []:
            if isinstance(acc, dict) and str(acc.get("url", "")).startswith("http"):
                for item in _account("email", email, str(acc.get("service_label") or acc.get("service_type") or "site"),
                                     acc["url"], {"found_by": "gravatar (verified)"}):
                    yield item


@transform(id="hibp_email", name="Email → breaches (Have I Been Pwned)", input_types=["email"], output_types=["breach"],
           passive=True, timeout=120,
           description="Data breaches this address appears in. Needs a HIBP API key in Plugins & API keys → People OSINT.")
async def hibp_email(inputs, options):
    key = get_secret("hibp_api_key")
    if not key:
        raise ValueError("set the Have I Been Pwned API key in Plugins & API keys → People OSINT first")
    for e in inputs:
        email = check_email(e.value)
        rows = await fetch(f"https://haveibeenpwned.com/api/v3/breachedaccount/{email}", params={"truncateResponse": "false"},
                           headers={"hibp-api-key": key}, ok_status=(200, 404))
        rows = rows if isinstance(rows, list) else []
        yield LogLine(f"{email}: in {len(rows)} breaches")
        for b in rows:
            name = str(b.get("Name", "")).strip()
            if not name:
                continue
            yield EntityOut("breach", name, str(b.get("Title") or name),
                            {"date": b.get("BreachDate"), "domain": b.get("Domain"), "data": b.get("DataClasses", []),
                             "pwn_count": b.get("PwnCount")})
            yield EdgeOut("email", email, "breach", name, "in_breach")


# ---- domains ------------------------------------------------------------------------------------------------
@transform(id="harvester", name="Domain → emails, people, hosts (theHarvester)", input_types=["domain"],
           output_types=["email", "person", "host", "ip", "url"], passive=True, timeout=1800,
           description="Collects email addresses, employee names and host names of a domain from search engines and "
                       "public sources. Needs theHarvester (Profile → Tools).")
async def harvester(inputs, options):
    sources = str(get_setting("harvester_sources") or "all").replace(" ", "").lower()
    if not re.fullmatch(r"[a-z0-9_]+(,[a-z0-9_]+)*", sources):
        raise ValueError("theHarvester sources setting: 'all' or a comma list of source names")
    limit = _int("harvester_limit", 300, 10, 5000)
    for e in inputs:
        domain = check_domain(e.value)
        out_dir, lines = _workdir("harvester"), []
        base = out_dir / "result"
        async for ln in _tool(["theHarvester", "-d", domain, "-b", sources, "-l", str(limit), "-f", str(base)], lines, cwd=out_dir):
            yield ln
        data = None
        for f in [base.with_suffix(".json"), base, *out_dir.glob("*.json")]:
            if f.is_file():
                data = parse.load_json(f.read_text(encoding="utf-8", errors="replace"))
                if data is not None:
                    break
        r = parse.harvester_report(data, lines, domain)
        yield LogLine(f"{domain}: {len(r['emails'])} emails, {len(r['people'])} people, {len(r['hosts'])} hosts")
        for em in r["emails"]:
            yield EntityOut("email", em, attrs={"found_by": "theHarvester"})
            yield EdgeOut("domain", domain, "email", em, "has_email")
        for name in r["people"]:
            yield EntityOut("person", name, attrs={"found_by": "theHarvester"})
            yield EdgeOut("domain", domain, "person", name, "associated_person")
        for host, ip in r["hosts"]:
            if host != domain:
                yield EntityOut("host", host)
                yield EdgeOut("domain", domain, "host", host, "has_host")
            if ip and re.fullmatch(r"[0-9a-f.:]+", ip):
                yield EntityOut("ip", ip)
                yield EdgeOut("host", host, "ip", ip, "resolves_to")
        for u in r["urls"]:
            yield EntityOut("url", u)
            yield EdgeOut("domain", domain, "url", u, "has_url")


# ---- phones and people --------------------------------------------------------------------------------------
@transform(id="phone_info", name="Phone → country, carrier, line type", input_types=["phone"], output_types=["phone", "location"],
           passive=True, timeout=300,
           description="Normalises the number (+country code) and adds country, and with phoneinfoga installed also "
                       "carrier and line type. Built-in country lookup works offline.")
async def phone_info(inputs, options):
    try:
        run_process(["phoneinfoga"], allow={"phoneinfoga"})  # only checks it is installed; starts nothing
        have_tool = True
    except ProcessError:
        have_tool = False
    for e in inputs:
        number = e164(e.value)
        code, country = phone_country(number)
        attrs = {"e164": number, **({"calling_code": "+" + code, "country": country} if code else {})}
        if have_tool:
            lines: list[str] = []
            async for ln in _tool(["phoneinfoga", "scan", "-n", number], lines):
                yield ln
            attrs |= {k: v for k, v in parse.phoneinfoga_lines(lines).items() if v}
        else:
            yield LogLine("phoneinfoga not installed: country from the built-in table only")
        yield EntityOut("phone", e.value, attrs=attrs)
        if attrs.get("country"):
            yield EntityOut("location", attrs["country"])
            yield EdgeOut("phone", e.value, "location", attrs["country"], "registered_in")


@transform(id="person_usernames", name="Person → likely usernames", input_types=["person"], output_types=["username"],
           passive=True, timeout=30,
           description="Common handle patterns from the name (janedoe, jane.doe, jdoe...). Offline: run maigret/sherlock "
                       "on the ones you think are worth checking.")
async def person_usernames(inputs, options):
    for e in inputs:
        guesses = username_guesses(e.value)
        yield LogLine(f"{e.value}: {', '.join(guesses) or 'no guesses'}")
        for u in guesses:
            yield EntityOut("username", u, attrs={"guess_from": e.value})
            yield EdgeOut("person", e.value, "username", u, "possible_username")
