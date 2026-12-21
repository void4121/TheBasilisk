"""Vulnerability scanners as transforms (ACTIVE: scope-checked by the core). Imports ONLY app.sdk + own files.

Every finding becomes a `vulnerability` entity linked to the scanned asset with `has_finding`. When a finding names
a CVE, the entity's value IS that CVE, so it merges with InternetDB CVEs and can be enriched (EPSS/KEV) by
passive_intel. searchsploit is a read-only ACTION (local ExploitDB copy; never touches a target), used by the
Exploitation page to suggest candidate exploits.
"""
import re
import tempfile
from pathlib import Path

from app.sdk import (EdgeOut, EntityOut, LogLine, ProcessError, action, current_run, get_setting, plugin_data_dir,
                     run_process, transform)

from . import parse
from .targets import web_target

PLUGIN_ID = "vuln_tools"
WEB_TYPES = ["domain", "host", "ip", "url"]
KEEP_LINES = 20000
TERM = re.compile(r"^[A-Za-z0-9 ._/+-]{1,80}$")


def _dir(tool: str) -> Path:
    ctx = current_run()
    base = plugin_data_dir(PLUGIN_ID) / tool / f"case_{ctx.case_id}"
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"job{ctx.job_id}-", dir=base))


def _int(key: str, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(get_setting(key) or default)))
    except (TypeError, ValueError):
        return default


async def _tool(argv: list[str], lines: list[str], ok_codes: tuple[int, ...] | None = (0,)):
    """Run a program, stream its output, keep up to KEEP_LINES. ok_codes=None accepts any exit code (some
    scanners use the exit code to report findings, not failure)."""
    yield LogLine("$ " + " ".join(argv))
    proc = run_process(argv, allow={argv[0]})
    async for ln in proc:
        if len(lines) < KEEP_LINES:
            lines.append(ln.text)
        yield ln
    if ok_codes is not None and proc.returncode not in ok_codes:
        raise RuntimeError(f"{argv[0]} exited with code {proc.returncode} (see output)")


def _emit(e, findings: list[dict], extra_keys: tuple[str, ...]):
    for f in findings:
        attrs = {"severity": f.get("severity"), "found_by": PLUGIN_ID}
        attrs.update({k: f[k] for k in extra_keys if f.get(k)})
        yield EntityOut("vulnerability", f["value"], f.get("label") or f["value"],
                        {k: v for k, v in attrs.items() if v})
        yield EdgeOut(e.type, e.value, "vulnerability", f["value"], "has_finding")


@transform(id="nuclei", name="Vulnerability scan (nuclei)", input_types=WEB_TYPES, output_types=["vulnerability"],
           passive=False, timeout=3600,
           description="ProjectDiscovery nuclei: thousands of templated checks (CVEs, exposures, misconfigurations). "
                       "ACTIVE. The first run downloads the template set. Lowest severity and rate limit are in the "
                       "plugin settings. Needs nuclei.")
async def nuclei(inputs, options):
    keep = parse.severities_at_least(str(get_setting("nuclei_min_severity") or "medium"), parse.SEV_ORDER)
    rate = _int("nuclei_rate_limit", 150, 1, 2000)
    for e in inputs:
        target, lines = web_target(e.type, e.value), []
        out = _dir("nuclei") / "out.jsonl"
        argv = ["nuclei", "-u", target, "-jsonl", "-o", str(out), "-silent", "-no-color",
                "-rate-limit", str(rate), "-severity", ",".join(keep)]
        async for ln in _tool(argv, lines):
            yield ln
        findings = parse.nuclei(out.read_text(errors="replace") if out.exists() else "\n".join(lines), keep)
        yield LogLine(f"{target}: {len(findings)} findings ({', '.join(keep)})", "result")
        for item in _emit(e, findings, ("cve", "template", "matched_at", "tags")):
            yield item


@transform(id="nikto", name="Web server scan (nikto)", input_types=WEB_TYPES, output_types=["vulnerability"],
           passive=False, timeout=3600,
           description="Nikto: known web-server problems, dangerous files, outdated software, missing headers. Noisy "
                       "but fast. ACTIVE. Needs nikto.")
async def nikto(inputs, options):
    for e in inputs:
        target, lines = web_target(e.type, e.value), []
        out = _dir("nikto") / "out.json"
        argv = ["nikto", "-h", target, "-Format", "json", "-output", str(out), "-nointeractive", "-maxtime", "900s", "-ask", "no"]
        async for ln in _tool(argv, lines, ok_codes=(0, 1)):
            yield ln
        findings = parse.nikto(out.read_text(errors="replace") if out.exists() else "")
        yield LogLine(f"{target}: {len(findings)} findings", "result")
        for item in _emit(e, findings, ("method", "url", "osvdb")):
            yield item


@transform(id="testssl", name="TLS/SSL scan (testssl.sh)", input_types=WEB_TYPES, output_types=["vulnerability"],
           passive=False, timeout=3600,
           description="testssl.sh: TLS/SSL weaknesses - Heartbleed, ROBOT, weak ciphers, bad certificates, protocol "
                       "support. ACTIVE. Lowest severity kept is in the plugin settings. Needs testssl.sh.")
async def testssl(inputs, options):
    floor = str(get_setting("testssl_severity") or "MEDIUM").upper()
    keep = parse.severities_at_least(floor, parse.TESTSSL_ORDER)
    for e in inputs:
        target, lines = web_target(e.type, e.value), []
        out = _dir("testssl") / "out.json"
        base = ["--jsonfile", str(out), "--quiet", "--color", "0", "--severity", floor, target]
        for i, binary in enumerate(("testssl.sh", "testssl")):   # Kali package name vs. some installs
            try:
                async for ln in _tool([binary, *base], lines, ok_codes=None):
                    yield ln
                break
            except ProcessError:
                if i:
                    raise
                yield LogLine("testssl.sh not found, trying 'testssl'")
        findings = parse.testssl(out.read_text(errors="replace") if out.exists() else "", keep)
        yield LogLine(f"{target}: {len(findings)} findings ({floor}+)", "result")
        for item in _emit(e, findings, ("cve", "id")):
            yield item


@action(id="searchsploit", description="Search the local Exploit-DB copy for candidate exploits (read-only).", timeout=120)
async def searchsploit(params):
    """Look up exploits for a CVE or keywords in the LOCAL ExploitDB (searchsploit). No network, no target traffic.

    Returns {"candidates": [{title, source, ref, url, path, type, platform}]}. Raises ValueError on a bad query."""
    term = str(params.get("q") or "").strip()
    if not TERM.match(term):
        raise ValueError("query must be a CVE or keywords (letters, numbers, spaces, . _ / + -)")
    tokens = [t for t in term.split() if not t.startswith("-")][:8]   # never let a term become an option flag
    if not tokens:
        raise ValueError("no searchable terms")
    proc = run_process(["searchsploit", "--json", *tokens], allow={"searchsploit"})
    text = "".join(ln.text + "\n" for ln in [x async for x in proc])
    return {"candidates": parse.searchsploit(text)}
