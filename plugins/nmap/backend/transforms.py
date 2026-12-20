"""nmap plugin: preset + custom (scan builder) scans as active transforms; builder/history actions.

Imports ONLY app.sdk and this plugin's own files (golden rule 1).
"""
import ipaddress
import re
import shlex
from typing import Any

from app.sdk import InputEntity, LogLine, action, current_run, run_process, transform

from . import history
from .options import build_args, describe
from .parse import parse_xml

COMMON = ["-v", "--stats-every", "15s"]
HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9])?\.)*[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$", re.I)
MIN_PREFIX = {4: 16, 6: 112}  # refuse sweeping bigger blocks than this
TARGET_TYPES = ["ip", "domain", "host", "netblock"]


def target_for(e: InputEntity) -> tuple[str, bool]:
    """Validate one input entity and return (nmap target, is_ipv6). Raises ValueError if unsafe."""
    v = e.value.strip()
    if e.type == "ip":
        ip = ipaddress.ip_address(v)
        return str(ip), ip.version == 6
    if e.type == "netblock":
        net = ipaddress.ip_network(v, strict=False)
        if net.prefixlen < MIN_PREFIX[net.version]:
            raise ValueError(f"{v}: block too large (max /{MIN_PREFIX[net.version]})")
        return str(net), net.version == 6
    if e.type in {"domain", "host"} and HOSTNAME.match(v):
        return v, False
    raise ValueError(f"not a valid {e.type} target: {v!r}")


async def _scan(inputs: list[InputEntity], args: list[str], label: str):
    """Run nmap once per address family, stream its output, save XML to the case history, yield results."""
    ctx = current_run()
    groups: dict[bool, list[str]] = {}
    for e in inputs:
        target, v6 = target_for(e)
        groups.setdefault(v6, []).append(target)
    for v6, targets in groups.items():
        scan_id = history.new_scan_id()
        xml = history.xml_path(ctx.case_id, scan_id)
        argv = ["nmap", *args, *COMMON, *(["-6"] if v6 else []), "-oX", str(xml), *targets]
        history.save_meta(ctx.case_id, scan_id, {"time": scan_id[:16], "label": label, "targets": targets,
                                                 "args": args + (["-6"] if v6 else []), "job_id": ctx.job_id})
        yield LogLine("$ " + shlex.join(argv))
        proc = run_process(argv, allow={"nmap"})
        async for line in proc:
            yield line
        if proc.returncode != 0:
            raise RuntimeError(f"nmap exited with code {proc.returncode} (see output)")
        for item in parse_xml(xml.read_text(encoding="utf-8"), inputs):
            yield item


def _preset_transform(tid: str, name: str, args: list[str], input_types: list[str], outputs: list[str],
                      timeout: int, description: str):
    async def fn(inputs, options):
        async for item in _scan(inputs, args, name):
            yield item
    fn.__name__ = tid
    return transform(id=tid, name=name, input_types=input_types, output_types=outputs, passive=False,
                     timeout=timeout, description=description)(fn)


quick_scan = _preset_transform("quick_scan", "Nmap: quick port scan (top 100)", ["-T4", "-F"], ["ip", "domain", "host"],
                               ["ip", "port"], 900, "nmap -T4 -F: the 100 most common TCP ports. Sends packets to the target.")
service_scan = _preset_transform("service_scan", "Nmap: service/version scan (top 1000)", ["-T4", "-sV", "--version-light"],
                                 ["ip", "domain", "host"], ["ip", "port"], 3600,
                                 "nmap -T4 -sV --version-light: top 1000 TCP ports and what software runs on them. Noisier.")
ping_sweep = _preset_transform("ping_sweep", "Nmap: ping sweep (who is up)", ["-sn"], ["netblock", "ip"], ["ip", "host"],
                               1800, "nmap -sn: finds live hosts in a range without scanning ports.")


@transform(id="custom_scan", name="Nmap: custom scan (scan builder)", input_types=TARGET_TYPES,
           output_types=["ip", "host", "port"], passive=False, timeout=4 * 3600, needs_options=True,
           description="Runs the options chosen in the Nmap tab's scan builder (options.selection).")
async def custom_scan(inputs, options):
    selection = options.get("selection")
    if not isinstance(selection, dict):
        raise ValueError("build the scan in the Nmap tab (this transform needs options.selection)")
    args, _, _ = build_args(selection)
    async for item in _scan(inputs, args, str(options.get("label") or "custom")):
        yield item


@action(id="catalog", description="Option catalog, built-in and saved presets.")
async def catalog(params):
    return describe() | {"user_presets": history.user_presets()}


@action(id="preview", description="The exact nmap command a selection produces, with warnings.")
async def preview(params):
    args, warnings, intrusive = build_args(params.get("selection") or {})
    targets = [str(t) for t in params.get("targets", [])][:20]
    return {"command": shlex.join(["nmap", *args, *COMMON, "-oX", "<case history>.xml", *targets]),
            "warnings": warnings, "intrusive": intrusive}


@action(id="save_preset", description="Save the current selection under a name.")
async def save_preset(params):
    selection: Any = params.get("selection") or {}
    build_args(selection)  # only valid selections can be saved
    return {"user_presets": history.save_preset(str(params.get("name", "")).strip(), selection)}


@action(id="delete_preset", description="Delete a saved preset.")
async def delete_preset(params):
    return {"user_presets": history.delete_preset(str(params.get("name", "")))}


def _case() -> int:
    case_id = current_run().case_id
    if case_id is None:
        raise ValueError("open a case first")
    return case_id


@action(id="history", description="Scans run in this case, newest first.")
async def scan_history(params):
    return {"scans": history.list_scans(_case())}


@action(id="diff", description="Hosts/ports that appeared, disappeared or changed between two scans of this case.")
async def scan_diff(params):
    return history.diff(_case(), str(params.get("old", "")), str(params.get("new", "")))
