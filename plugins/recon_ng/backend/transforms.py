"""recon-ng plugin: modules as transforms, marketplace + status as actions. Imports ONLY app.sdk (+ own files)."""
import asyncio
import uuid

from app.sdk import LogLine, ProcessError, action, current_run, plugin_data_dir, run_process, transform

from .cli import BASE, PLUGIN_ID, PROGRAM, check_module, clean, env, home, parse_marketplace, run_collect, \
    sync_keys, workspace_db, workspace_name
from .workspace import TABLES, new_rows, snapshot, to_graph

ALL_TYPES = ["domain", "host", "ip", "netblock", "email", "company", "username", "person", "url"]
_locks: dict[int, asyncio.Lock] = {}  # one run at a time per case workspace


async def _run_module(inputs, module: str):
    module = check_module(module)
    case_id = current_run().case_id
    values = [e.value for e in inputs]
    if any("\n" in v or "\r" in v for v in values):
        raise ValueError("input values must be single lines")
    lock = _locks.setdefault(case_id, asyncio.Lock())
    async with lock:
        keys = sync_keys()
        tmp = plugin_data_dir(PLUGIN_ID) / "tmp"
        tmp.mkdir(exist_ok=True)
        source = tmp / f"source-{uuid.uuid4().hex}.txt"
        source.write_text("\n".join(values) + "\n")
        try:
            db = workspace_db(case_id)
            before = snapshot(db)
            argv = [*BASE, "-w", workspace_name(case_id), "-m", module, "-o", f"SOURCE={source}", "-x"]
            yield LogLine(f"$ recon-cli -w {workspace_name(case_id)} -m {module} -o SOURCE=<{len(values)} inputs> -x"
                          f"   ({keys} API keys available)")
            proc = run_process(argv, allow={PROGRAM}, env=env())
            invalid = False
            async for line in proc:
                text = clean(line.text)
                invalid = invalid or "Invalid module" in text
                if text.strip():
                    yield LogLine(text, line.stream)
            if invalid:
                raise RuntimeError(f"module {module} is not installed: install it in the recon-ng tab")
            if proc.returncode != 0:
                raise RuntimeError(f"recon-cli exited with code {proc.returncode} (see output)")
            for item in to_graph(new_rows(db, before), inputs):
                yield item
        finally:
            source.unlink(missing_ok=True)


@transform(id="run_module", name="recon-ng: run a module", input_types=ALL_TYPES, output_types=ALL_TYPES,
           passive=False, timeout=1800, needs_options=True,
           description="Runs the module picked in the recon-ng tab on the selected entities (always scope-checked, "
                       "because some modules contact the target directly).")
async def run_module(inputs, options):
    if not options.get("module"):
        raise ValueError("pick a module in the recon-ng tab (this transform needs options.module)")
    async for item in _run_module(inputs, str(options["module"])):
        yield item


def _preset(tid: str, name: str, module: str, input_types: list[str], output_types: list[str], what: str):
    async def fn(inputs, options):
        async for item in _run_module(inputs, module):
            yield item
    fn.__name__ = tid
    return transform(id=tid, name=name, input_types=input_types, output_types=output_types, passive=True,
                     timeout=900, description=f"{what} (recon-ng {module}; install it in the recon-ng tab first).")(fn)


hackertarget = _preset("hackertarget", "recon-ng: subdomains (HackerTarget)", "recon/domains-hosts/hackertarget",
                       ["domain"], ["host", "ip"], "Asks HackerTarget's passive DNS for hosts under a domain")
cert_transparency = _preset("certificate_transparency", "recon-ng: subdomains (certificate logs)",
                            "recon/domains-hosts/certificate_transparency", ["domain"], ["host"],
                            "Searches public TLS certificate logs (crt.sh) for host names")
whois_pocs = _preset("whois_pocs", "recon-ng: whois contacts", "recon/domains-contacts/whois_pocs",
                     ["domain"], ["email", "person"], "Gets points of contact from whois records")
profiler = _preset("profiler", "recon-ng: username profiles", "recon/profiles-profiles/profiler",
                   ["username"], ["url", "username"], "Checks hundreds of sites for accounts with this username")


@action(id="status", description="Is recon-cli installed; where is its home; this case's workspace.")
async def status(params):
    try:
        run_process([PROGRAM], allow={PROGRAM})  # validates only; nothing is started
    except ProcessError as exc:
        return {"installed": False, "message": str(exc)}
    case_id = current_run().case_id
    info = {"installed": True, "home": str(home()), "keys_set": sync_keys()}
    if case_id is not None:
        db = workspace_db(case_id)
        info |= {"workspace": workspace_name(case_id), "rows": snapshot(db) if db.exists() else {t: 0 for t in TABLES}}
    return info


@action(id="marketplace", description="List marketplace modules (refresh=true downloads the index first).",
        timeout=180)
async def marketplace(params):
    args = (["-C", "marketplace refresh"] if params.get("refresh") else []) + ["-C", "marketplace search"]
    lines, code = await run_collect(args)
    modules = parse_marketplace(lines)
    return {"modules": modules, "exit_code": code, "output": [] if modules else lines[-30:]}


async def _market(verb: str, module: str) -> dict:
    lines, code = await run_collect(["-C", f"marketplace {verb} {check_module(module)}"])
    ok = code == 0 and not any("Invalid module" in ln or "not found" in ln.lower() for ln in lines)
    return {"ok": ok, "output": lines[-30:]}


@action(id="install", description="Install a marketplace module (and nothing else).", timeout=600)
async def install(params):
    return await _market("install", str(params.get("module", "")))


@action(id="remove", description="Remove an installed module.", timeout=120)
async def remove(params):
    return await _market("remove", str(params.get("module", "")))
