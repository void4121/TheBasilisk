"""Kali recon programs as transforms. Imports ONLY app.sdk and its own files.

subfinder / amass run in passive mode (third-party sources only). dnsrecon, whatweb, httpx and gowitness contact
the target, so they are ACTIVE (scope-checked by the core). Active ones take only domain/host/ip entities: those
are the types the core's scope check understands (a url entity would slip past it).
"""
import base64
import json
import tempfile
import time
from pathlib import Path

from app.sdk import EdgeOut, EntityOut, LogLine, action, current_run, get_setting, plugin_data_dir, run_process, transform

from . import parse
from .targets import domain as check_domain, web_target

PLUGIN_ID = "recon_tools"
WEB_TYPES = ["domain", "host", "ip"]
KEEP_LINES = 20000
SHOT_EXT = {".png", ".jpg", ".jpeg"}
MAX_SHOT_BYTES = 3 * 1024 * 1024


def _dir(tool: str) -> Path:
    ctx = current_run()
    base = plugin_data_dir(PLUGIN_ID) / tool / f"case_{ctx.case_id}"
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"job{ctx.job_id}-", dir=base))


async def _tool(argv: list[str], lines: list[str], cwd: Path | None = None, ok_codes: tuple[int, ...] = (0,)):
    yield LogLine("$ " + " ".join(argv))
    proc = run_process(argv, allow={argv[0]}, cwd=str(cwd) if cwd else None)
    async for ln in proc:
        if len(lines) < KEEP_LINES:
            lines.append(ln.text)
        yield ln
    if proc.returncode not in ok_codes:
        raise RuntimeError(f"{argv[0]} exited with code {proc.returncode} (see output)")


def _int(key: str, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(get_setting(key) or default)))
    except (TypeError, ValueError):
        return default


def _web_items(src_type: str, src: str, hits: list[dict], tool: str) -> list:
    out: list = []
    for h in hits:
        url = h["url"]
        out += [EntityOut("url", url, attrs={k: v for k, v in {"status": h.get("status"), "title": h.get("title"),
                                                                "tech": h.get("tech"), "found_by": tool}.items() if v}),
                EdgeOut(src_type, src, "url", url, "serves")]
        for t in h.get("tech") or []:
            out += [EntityOut("software", t), EdgeOut("url", url, "software", t, "runs")]
    return out


# ---- passive subdomains -------------------------------------------------------------------------------------
@transform(id="subfinder", name="Subdomains (subfinder)", input_types=["domain"], output_types=["host"], passive=True,
           timeout=1800, description="Passive subdomain discovery from many public sources (add API keys in "
                                     "~/.config/subfinder/provider-config.yaml for more). Needs subfinder.")
async def subfinder(inputs, options):
    for e in inputs:
        d, lines = check_domain(e.value), []
        async for ln in _tool(["subfinder", "-d", d, "-silent"], lines):
            yield ln
        names = parse.names_under(lines, d)
        yield LogLine(f"{d}: {len(names)} subdomains")
        for n in names:
            yield EntityOut("host", n, attrs={"found_by": "subfinder"})
            yield EdgeOut("domain", d, "host", n, "has_host")


@transform(id="amass", name="Subdomains (amass, passive)", input_types=["domain"], output_types=["host"], passive=True,
           timeout=3 * 3600, description="OWASP Amass in passive mode (no traffic to the target). Slow but thorough; "
                                         "time limit in the plugin settings. Needs amass.")
async def amass(inputs, options):
    minutes = _int("amass_minutes", 10, 1, 120)
    for e in inputs:
        d, lines = check_domain(e.value), []
        async for ln in _tool(["amass", "enum", "-passive", "-d", d, "-timeout", str(minutes)], lines):
            yield ln
        names = parse.names_under(lines, d)
        yield LogLine(f"{d}: {len(names)} subdomains")
        for n in names:
            yield EntityOut("host", n, attrs={"found_by": "amass"})
            yield EdgeOut("domain", d, "host", n, "has_host")


# ---- active -------------------------------------------------------------------------------------------------
@transform(id="dnsrecon", name="DNS records + zone transfer test (dnsrecon)", input_types=["domain"],
           output_types=["host", "ip"], passive=False, timeout=900,
           description="Standard DNS enumeration: A/AAAA, NS, MX, SOA, TXT, SRV records and a zone transfer attempt "
                       "against each name server. ACTIVE: asks the target's own name servers. Needs dnsrecon.")
async def dnsrecon(inputs, options):
    for e in inputs:
        d, lines = check_domain(e.value), []
        out = _dir("dnsrecon") / "result.json"
        async for ln in _tool(["dnsrecon", "-d", d, "-t", "std", "-j", str(out)], lines):
            yield ln
        r = parse.dnsrecon(parse.json_records(out.read_text(errors="replace")) if out.exists() else [], d)
        yield LogLine(f"{d}: {len(r['a'])} addresses, {len(r['ns'])} NS, {len(r['mx'])} MX, {len(r['srv'])} SRV")
        if r["axfr"]:
            yield LogLine(f"ZONE TRANSFER ALLOWED: {', '.join(r['axfr'])}", "stderr")
            yield EntityOut("domain", d, attrs={"zone_transfer": "allowed"})
        for name, addr in r["a"]:
            if name != d:
                yield EntityOut("host", name)
                yield EdgeOut("domain", d, "host", name, "has_host")
            if addr:
                yield EntityOut("ip", addr)
                yield EdgeOut("host" if name != d else "domain", name, "ip", addr, "resolves_to")
        for kind, rel in (("ns", "name_server"), ("mx", "mail_server")):
            for name, addr in r[kind]:
                yield EntityOut("host", name, attrs={"role": kind})
                yield EdgeOut("domain", d, "host", name, rel)
                if addr:
                    yield EntityOut("ip", addr)
                    yield EdgeOut("host", name, "ip", addr, "resolves_to")
        for name, port, addr in r["srv"]:
            yield EntityOut("host", name, attrs={"srv_port": port})
            yield EdgeOut("domain", d, "host", name, "srv_record")
        if r["txt"]:
            yield EntityOut("domain", d, attrs={"txt": r["txt"][:30]})


@transform(id="whatweb", name="Web technologies (whatweb)", input_types=WEB_TYPES, output_types=["url", "software"],
           passive=False, timeout=1800,
           description="Fingerprints the web site: server, CMS, frameworks, page title. ACTIVE (sends HTTP requests "
                       "to the target). Needs whatweb.")
async def whatweb(inputs, options):
    level = "3" if str(get_setting("whatweb_aggression")) == "3" else "1"
    for e in inputs:
        target, lines = web_target(e.type, e.value), []
        out = _dir("whatweb") / "result.json"
        async for ln in _tool(["whatweb", "--color=never", "--no-errors", "-a", level, f"--log-json={out}", target], lines):
            yield ln
        hits = parse.whatweb(parse.json_records(out.read_text(errors="replace")) if out.exists() else [])
        yield LogLine(f"{target}: {len(hits)} responses")
        for item in _web_items(e.type, e.value, hits, "whatweb"):
            yield item


@transform(id="httpx", name="HTTP probe: status, title, tech (httpx)", input_types=WEB_TYPES, output_types=["url", "software", "ip"],
           passive=False, timeout=1800,
           description="Checks http and https on each target: status code, page title, web server, technologies. "
                       "ACTIVE. Needs httpx-toolkit (Kali's name for ProjectDiscovery httpx).")
async def httpx(inputs, options):
    work = _dir("httpx")
    targets = [e.value.strip() if e.type != "ip" else e.value.strip() for e in inputs]
    for e in inputs:
        web_target(e.type, e.value)  # validates
    (work / "targets.txt").write_text("\n".join(targets) + "\n")
    lines: list[str] = []
    argv = ["httpx-toolkit", "-l", str(work / "targets.txt"), "-silent", "-json", "-title", "-status-code", "-tech-detect",
            "-web-server", "-ip", "-follow-redirects", "-o", str(work / "result.jsonl")]
    async for ln in _tool(argv, lines):
        yield ln
    out = work / "result.jsonl"
    hits = parse.httpx(parse.json_records(out.read_text(errors="replace") if out.exists() else "\n".join(lines)))
    yield LogLine(f"{len(hits)} live web services")
    by_host = {e.value.strip().lower(): e for e in inputs}
    for h in hits:
        host = h["url"].split("://", 1)[-1].split("/", 1)[0].split(":")[0].strip("[]").lower()
        src = by_host.get(host) or inputs[0]
        for item in _web_items(src.type, src.value, [h], "httpx"):
            yield item
        for ip in h.get("ips") or []:
            if src.type != "ip":
                yield EntityOut("ip", ip)
                yield EdgeOut(src.type, src.value, "ip", ip, "resolves_to")


def _shots_dir(case_id: int | None) -> Path:
    d = plugin_data_dir(PLUGIN_ID) / "screenshots" / f"case_{case_id}"
    d.mkdir(parents=True, exist_ok=True)
    return d


@transform(id="gowitness", name="Screenshot web pages (gowitness)", input_types=WEB_TYPES, output_types=["url"],
           passive=False, timeout=1800,
           description="Takes a screenshot of http:// and https:// for each target; view them in the Screenshots tab. "
                       "ACTIVE. Needs gowitness (and Chromium).")
async def gowitness(inputs, options):
    shots = _shots_dir(current_run().case_id)
    index_file = shots / "index.json"
    index = json.loads(index_file.read_text()) if index_file.exists() else {}
    work = _dir("gowitness")
    for e in inputs:
        base = web_target(e.type, e.value)
        for url in (base, base.replace("http://", "https://", 1)):
            before = {p.name for p in shots.iterdir()}
            jsonl = work / "results.jsonl"
            v3 = ["gowitness", "scan", "single", "--url", url, "--screenshot-path", str(shots)]
            attempts = [(v3 + ["--write-jsonl", "--write-jsonl-file", str(jsonl)], (0,)),   # 3.x: also save title, status
                        (v3, (0,)),                                                         # early 3.x
                        (["gowitness", "single", "--screenshot-path", str(shots), url], (0, 1))]  # 2.x
            for i, (argv, ok) in enumerate(attempts):
                try:
                    async for ln in _tool(argv, [], ok_codes=ok):
                        yield ln
                    break
                except RuntimeError:
                    if i == len(attempts) - 1:
                        raise
                    yield LogLine("retrying with an older gowitness command line")
            info = parse.gowitness_result(jsonl.read_text(errors="replace") if jsonl.exists() else "", url)
            new = [p for p in shots.iterdir() if p.name not in before and p.suffix.lower() in SHOT_EXT]
            if not new:
                yield LogLine(f"{url}: no screenshot ({info.get('error') or 'not reachable?'})")
                continue
            for p in new:
                index[p.name] = {"url": url, "time": time.strftime("%Y-%m-%d %H:%M"), "entity": e.value,
                                 **{k: v for k, v in info.items() if k in ("title", "status", "final_url")}}
            yield EntityOut("url", url, attrs={"screenshot": new[0].name, **{k: v for k, v in info.items() if k != "error"}})
            yield EdgeOut(e.type, e.value, "url", url, "serves")
    index_file.write_text(json.dumps(index, indent=1))


@action(id="screenshots", description="This case's screenshots (newest first) as data URLs.", timeout=60)
async def screenshots(params):
    shots = _shots_dir(current_run().case_id)
    index = json.loads((shots / "index.json").read_text()) if (shots / "index.json").exists() else {}
    files = sorted((p for p in shots.iterdir() if p.suffix.lower() in SHOT_EXT), key=lambda p: p.stat().st_mtime, reverse=True)
    limit = max(1, min(int(params.get("limit", 60)), 200))
    out = []
    for p in files[:limit]:
        if p.stat().st_size > MAX_SHOT_BYTES:
            continue
        mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
        meta = index.get(p.name, {})
        out.append({"file": p.name, "url": meta.get("url", p.stem), "time": meta.get("time", ""), "entity": meta.get("entity", ""),
                    "data": f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}"})
    return {"screenshots": out, "total": len(files)}
