"""OpenVAS / Greenbone plugin: vulnerability scans as jobs, report import, gvmd status for the tab.

Imports ONLY app.sdk (+ its own files). Talks to gvmd over GMP (no external program is started).
"""
import asyncio
import ipaddress
import re
import time
import xml.etree.ElementTree as ET

from app.sdk import LogLine, action, current_run, get_setting, plugin_data_dir, transform

from .gmp import GmpError, check_uuid, connect
from .report import LEVELS, findings, summary, to_graph

PLUGIN_ID = "openvas"
TARGET_TYPES = ["ip", "host", "domain", "netblock"]
HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9_]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
DEFAULTS = {"config": "Full and fast", "port_list": "All IANA assigned TCP", "scanner": "OpenVAS Default"}
FINISHED = {"Done"}
FAILED = {"Stopped", "Interrupted"}  # "Stop Requested" is transient: keep polling
ALIVE = {"Scan Config Default", "ICMP Ping", "TCP-ACK Service Ping", "TCP-SYN Service Ping", "ARP Ping",
         "ICMP, TCP-ACK Service & ARP Ping", "Consider Alive"}


def check_targets(inputs) -> list[str]:
    """Validate every target before it reaches gvmd: IPs, CIDRs (max /16 or /112), host names. No commas/spaces."""
    hosts = []
    for e in inputs:
        v = e.value.strip().lower()
        if e.type == "ip":
            hosts.append(str(ipaddress.ip_address(v)))
        elif e.type == "netblock":
            net = ipaddress.ip_network(v, strict=False)
            if net.prefixlen < (16 if net.version == 4 else 112):
                raise ValueError(f"{v}: netblock too large for one scan (max /16 for IPv4, /112 for IPv6)")
            hosts.append(str(net))
        elif HOSTNAME.match(v):
            hosts.append(v)
        else:
            raise ValueError(f"not a valid scan target: {e.value!r}")
    if not hosts:
        raise ValueError("select at least one ip, host, domain or netblock")
    return sorted(set(hosts))


async def _pick(gmp, options: dict, key: str, listing) -> str:
    """Option id (validated against gvmd's list) or the default by name."""
    items = await listing()
    want = options.get(f"{key}_id")
    if want:
        want = check_uuid(want, f"{key}_id")
        if not any(i["id"] == want for i in items):
            raise ValueError(f"gvmd has no {key} with id {want}")
        return want
    hit = next((i for i in items if i["name"] == DEFAULTS[key]), None) or (items[0] if items else None)
    if hit is None:
        raise GmpError(f"gvmd has no {key.replace('_', ' ')}s: has the feed sync finished? (sudo greenbone-feed-sync)")
    return hit["id"]


def _min_severity() -> float:
    return LEVELS.get(str(get_setting("import_levels") or ""), 0.1)


def _save(report_id: str, xml: bytes) -> str:
    folder = plugin_data_dir(PLUGIN_ID) / "reports" / f"case_{int(current_run().case_id or 0)}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{check_uuid(report_id, 'report id')}.xml"
    path.write_bytes(xml)
    return str(path)


async def _import(report_id: str, inputs, only_inputs: bool):
    min_qod = int(get_setting("min_qod") or 0)
    async with connect() as gmp:
        rep = await gmp.report(report_id, min_qod)
    path = _save(report_id, ET.tostring(rep))
    rows = findings(rep, _min_severity(), min_qod)
    yield LogLine(f"Report {report_id} saved to {path}")
    yield LogLine(summary(rows), "result")
    for item in to_graph(rows, inputs, only_inputs=only_inputs):
        yield item


@transform(id="scan", name="OpenVAS: vulnerability scan", input_types=TARGET_TYPES,
           output_types=["ip", "host", "port", "vulnerability"], passive=False, timeout=24 * 3600,
           description="Creates a target and task in your local OpenVAS (gvmd), runs it (default scan config "
                       "'Full and fast'), shows progress, then adds hosts, ports and findings to the graph. "
                       "Intrusive: only scan systems you are authorised to test.")
async def scan(inputs, options):
    hosts = check_targets(inputs)
    ctx = current_run()
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    name = f"osint case {ctx.case_id} job {ctx.job_id} {stamp}"
    alive = str(options.get("alive_test") or get_setting("alive_test") or "Scan Config Default")
    if alive not in ALIVE:
        raise ValueError(f"unknown alive test {alive!r}")
    async with connect() as gmp:
        version = await gmp.version()
        config_id = await _pick(gmp, options, "config", gmp.scan_configs)
        port_list_id = await _pick(gmp, options, "port_list", gmp.port_lists)
        scanner_id = await _pick(gmp, options, "scanner", gmp.scanners)
        target_id = await gmp.create_target(name, hosts, port_list_id, None if alive == "Scan Config Default" else alive)
        task_id = await gmp.create_task(name, "Created by the OSINT platform", config_id, target_id, scanner_id)
        report_id = await gmp.start_task(task_id)
    yield LogLine(f"gvmd {version}: task {task_id} started on {len(hosts)} target(s): {', '.join(hosts[:10])}"
                  f"{' …' if len(hosts) > 10 else ''}")
    yield LogLine("The task is also visible in Greenbone's web UI. Cancelling this job stops the task.")
    poll = max(1, int(get_setting("poll_seconds") or 15))
    last = ("", -1)
    try:
        while True:
            await asyncio.sleep(poll)
            async with connect() as gmp:
                info = await gmp.task(task_id)
            now = (info["status"], info["progress"])
            if now != last:
                yield LogLine(f"{info['status']}: {info['progress']}%")
                last = now
            if info["status"] in FINISHED:
                break
            if info["status"] in FAILED:
                yield LogLine(f"OpenVAS task ended as {info['status']}: importing the partial results.", "stderr")
                break
    except asyncio.CancelledError:
        await asyncio.shield(_stop(task_id))
        raise
    async for item in _import(report_id, inputs, only_inputs=False):
        yield item


async def _stop(task_id: str) -> None:
    try:
        async with connect() as gmp:
            await gmp.stop_task(task_id)
    except Exception:  # noqa: BLE001 - best effort while the job is being cancelled
        pass


@transform(id="import_report", name="OpenVAS: import an existing report", input_types=TARGET_TYPES,
           output_types=["ip", "host", "port", "vulnerability"], passive=True, timeout=1800, needs_options=True,
           description="Reads a finished report from your local gvmd (e.g. a scan you ran in Greenbone's web UI) and "
                       "adds the findings for the selected entities to the graph. Sends nothing to the targets.")
async def import_report(inputs, options):
    report_id = check_uuid(options.get("report_id"), "report_id")
    async for item in _import(report_id, inputs, only_inputs=True):
        yield item


@action(id="status", description="Connect to gvmd: version, scan configs, port lists, scanners (for the tab).")
async def status(params):
    try:
        async with connect() as gmp:
            return {"ok": True, "version": await gmp.version(), "configs": await gmp.scan_configs(),
                    "port_lists": await gmp.port_lists(), "scanners": await gmp.scanners(), "defaults": DEFAULTS,
                    "alive_tests": sorted(ALIVE), "alive_default": str(get_setting("alive_test") or "Scan Config Default")}
    except GmpError as exc:
        return {"ok": False, "message": str(exc)}


@action(id="tasks", description="Recent gvmd tasks (any, including ones made in Greenbone's web UI).")
async def tasks(params):
    try:
        async with connect() as gmp:
            return {"ok": True, "tasks": await gmp.tasks()}
    except GmpError as exc:
        return {"ok": False, "message": str(exc), "tasks": []}
