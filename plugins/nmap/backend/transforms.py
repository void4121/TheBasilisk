"""nmap plugin: preset scans as active transforms. Imports ONLY app.sdk (golden rule 1)."""
import ipaddress
import re
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from app.sdk import EdgeOut, EntityOut, InputEntity, LogLine, plugin_data_dir, run_process, transform

PLUGIN_ID = "nmap"
COMMON = ["-v", "--stats-every", "15s"]
HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9])?\.)*[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$", re.I)
MIN_PREFIX = {4: 16, 6: 112}  # refuse sweeping bigger blocks than this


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


def parse_xml(xml_text: str, inputs: list[InputEntity]) -> list[EntityOut | EdgeOut]:
    """Turn nmap -oX output into entities/edges: up hosts, open ports, names, netblock membership."""
    by_value = {e.value.lower(): e for e in inputs}
    nets = [(e, ipaddress.ip_network(e.value, strict=False)) for e in inputs if e.type == "netblock"]
    out: list[EntityOut | EdgeOut] = []
    for host in ET.fromstring(xml_text).iter("host"):
        status = host.find("status")
        if status is None or status.get("state") != "up":
            continue
        attrs: dict = {}
        ip = None
        for a in host.findall("address"):
            if a.get("addrtype") in {"ipv4", "ipv6"}:
                ip = a.get("addr")
            elif a.get("addrtype") == "mac":
                attrs.update(mac=a.get("addr"), vendor=a.get("vendor", ""))
        if not ip:
            continue
        out.append(EntityOut("ip", ip, attrs={"state": "up", **attrs}))
        for e, net in nets:
            if ipaddress.ip_address(ip) in net:
                out.append(EdgeOut("netblock", e.value, "ip", ip, "contains"))
        for hn in host.iter("hostname"):
            name = (hn.get("name") or "").lower()
            if not name:
                continue
            src = by_value.get(name)
            if src is not None and src.type in {"domain", "host"}:
                out.append(EdgeOut(src.type, src.value, "ip", ip, "resolves_to"))
            elif hn.get("type") == "PTR":
                out.append(EntityOut("host", name))
                out.append(EdgeOut("ip", ip, "host", name, "ptr"))
        for port in host.iter("port"):
            state = port.find("state")
            if state is None or state.get("state") != "open":
                continue
            proto, num = port.get("protocol", "tcp"), port.get("portid", "")
            svc = port.find("service")
            info = {k: (svc.get(k, "") if svc is not None else "") for k in ("name", "product", "version", "extrainfo")}
            value = f"{ip}:{num}/{proto}"
            label = f"{num}/{proto} {info['name']}".strip()
            out.append(EntityOut("port", value, label, {"state": "open", "service": info["name"], "product": info["product"],
                                                        "version": " ".join(filter(None, [info["version"], info["extrainfo"]]))}))
            out.append(EdgeOut("ip", ip, "port", value, "has_port"))
    return out


def _xml_path() -> Path:
    scans = plugin_data_dir(PLUGIN_ID) / "scans"
    scans.mkdir(exist_ok=True)
    return scans / f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}.xml"


async def _scan(inputs: list[InputEntity], preset: list[str]):
    """Run nmap once per address family and yield its output lines, then the parsed results."""
    groups: dict[bool, list[str]] = {}
    for e in inputs:
        target, v6 = target_for(e)
        groups.setdefault(v6, []).append(target)
    for v6, targets in groups.items():
        xml = _xml_path()
        argv = ["nmap", *preset, *COMMON, *(["-6"] if v6 else []), "-oX", str(xml), *targets]
        yield LogLine("$ " + " ".join(argv))
        proc = run_process(argv, allow={"nmap"})
        async for line in proc:
            yield line
        if proc.returncode != 0:
            raise RuntimeError(f"nmap exited with code {proc.returncode} (see output)")
        for item in parse_xml(xml.read_text(encoding="utf-8"), inputs):
            yield item


@transform(id="quick_scan", name="Nmap: quick port scan (top 100)", input_types=["ip", "domain", "host"],
           output_types=["ip", "port"], passive=False, timeout=900,
           description="nmap -T4 -F: the 100 most common TCP ports. Sends packets to the target.")
async def quick_scan(inputs, options):
    async for item in _scan(inputs, ["-T4", "-F"]):
        yield item


@transform(id="service_scan", name="Nmap: service/version scan (top 1000)", input_types=["ip", "domain", "host"],
           output_types=["ip", "port"], passive=False, timeout=3600,
           description="nmap -T4 -sV --version-light: top 1000 TCP ports and what software runs on them. Noisier.")
async def service_scan(inputs, options):
    async for item in _scan(inputs, ["-T4", "-sV", "--version-light"]):
        yield item


@transform(id="ping_sweep", name="Nmap: ping sweep (who is up)", input_types=["netblock", "ip"],
           output_types=["ip", "host"], passive=False, timeout=1800,
           description="nmap -sn: finds live hosts in a range without scanning ports.")
async def ping_sweep(inputs, options):
    async for item in _scan(inputs, ["-sn"]):
        yield item
