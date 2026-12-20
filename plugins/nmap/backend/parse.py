"""nmap XML -> graph data, and -> a compact summary used for history and diffs."""
import ipaddress
import xml.etree.ElementTree as ET

from app.sdk import EdgeOut, EntityOut, InputEntity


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


def summarize(xml_text: str) -> dict[str, dict]:
    """{ip: {"hostnames": [...], "ports": {"22/tcp": "ssh OpenSSH 9.6p1"}}} for hosts that were up."""
    hosts: dict[str, dict] = {}
    for host in ET.fromstring(xml_text).iter("host"):
        status = host.find("status")
        ip = next((a.get("addr") for a in host.findall("address") if a.get("addrtype") in {"ipv4", "ipv6"}), None)
        if status is None or status.get("state") != "up" or not ip:
            continue
        ports = {}
        for port in host.iter("port"):
            state = port.find("state")
            if state is None or state.get("state") != "open":
                continue
            svc = port.find("service")
            desc = " ".join(filter(None, [svc.get(k, "") for k in ("name", "product", "version")])) if svc is not None else ""
            ports[f"{port.get('portid')}/{port.get('protocol', 'tcp')}"] = desc
        names = sorted({(h.get("name") or "").lower() for h in host.iter("hostname")} - {""})
        hosts[ip] = {"hostnames": names, "ports": ports}
    return hosts
