"""OpenVAS report XML -> graph data (ip, host, port, vulnerability) and a severity summary."""
import ipaddress
import xml.etree.ElementTree as ET

from app.sdk import EdgeOut, EntityOut, InputEntity

# Lowest severity imported per "import_levels" setting (CVSS-like 0-10; 0 = log/informational).
LEVELS = {"Critical and High": 7.0, "Medium and above": 4.0, "Low and above": 0.1, "Everything (incl. log)": 0.0}


def threat_of(severity: float) -> str:
    return "Critical" if severity >= 9.0 else "High" if severity >= 7.0 else "Medium" if severity >= 4.0 else "Low" if severity > 0 else "Log"


def _tags(text: str) -> dict[str, str]:
    """NVT tags come as 'summary=...|insight=...|solution_type=...'."""
    out = {}
    for part in (text or "").split("|"):
        k, sep, v = part.partition("=")
        if sep:
            out[k.strip()] = v.strip()
    return out


def findings(report: ET.Element, min_severity: float, min_qod: int = 0) -> list[dict]:
    """Flatten the report's results into dicts, skipping anything below min_severity or min_qod."""
    rows = []
    for r in report.findall(".//results/result"):
        try:
            sev = float(r.findtext("severity") or 0)
        except ValueError:
            sev = 0.0
        if sev < min_severity:
            continue
        qod = int(float(r.findtext("qod/value") or 0))
        if qod < min_qod:
            continue
        host_el = r.find("host")
        ip = (host_el.text or "").strip() if host_el is not None else ""
        if not ip:
            continue
        nvt = r.find("nvt")
        tags = _tags(nvt.findtext("tags", "") if nvt is not None else "")
        cves = sorted({ref.get("id", "") for ref in (nvt.iter("ref") if nvt is not None else []) if ref.get("type") == "cve"})
        legacy = (nvt.findtext("cve", "") if nvt is not None else "") or ""
        cves += [c.strip() for c in legacy.split(",") if c.strip().upper().startswith("CVE-") and c.strip() not in cves]
        rows.append({
            "ip": ip, "hostname": (host_el.findtext("hostname") or "").strip().lower() if host_el is not None else "",
            "port": (r.findtext("port") or "").strip(), "name": (r.findtext("name") or (nvt.findtext("name") if nvt is not None else "") or "").strip(),
            "oid": nvt.get("oid", "") if nvt is not None else "", "severity": sev, "threat": threat_of(sev),
            "qod": qod, "cves": cves,
            "summary": tags.get("summary", ""), "insight": tags.get("insight", ""), "impact": tags.get("impact", ""),
            "solution": (nvt.findtext("solution") if nvt is not None else "") or tags.get("solution", ""),
            "solution_type": (nvt.find("solution").get("type", "") if nvt is not None and nvt.find("solution") is not None else tags.get("solution_type", "")),
            "detail": (r.findtext("description") or "").strip()[:2000],
        })
    return rows


def _matches(row: dict, inputs: list[InputEntity]) -> bool:
    """Does this finding belong to one of the selected entities? (used when importing an existing report)"""
    try:
        addr = ipaddress.ip_address(row["ip"])
    except ValueError:
        addr = None
    for e in inputs:
        v = e.value.lower()
        if e.type == "ip" and v == row["ip"].lower():
            return True
        if e.type == "netblock" and addr is not None:
            try:
                if addr in ipaddress.ip_network(v, strict=False):
                    return True
            except ValueError:
                pass
        if e.type in {"host", "domain"} and row["hostname"] and (row["hostname"] == v or row["hostname"].endswith("." + v)):
            return True
    return False


def to_graph(rows: list[dict], inputs: list[InputEntity], only_inputs: bool = False) -> list[EntityOut | EdgeOut]:
    """Entities/edges for findings: ip -> port -> vulnerability (or ip -> vulnerability for host-level findings).

    One vulnerability entity per NVT name, shared by every affected port/host, so the graph shows which hosts share
    a problem. Severity, CVEs, solution etc. are attributes; the full per-host detail stays in the saved report.
    """
    if only_inputs:
        rows = [r for r in rows if _matches(r, inputs)]
    nets = []
    for e in inputs:
        if e.type == "netblock":
            try:
                nets.append((e, ipaddress.ip_network(e.value, strict=False)))
            except ValueError:
                pass
    by_value = {e.value.lower(): e for e in inputs}
    out: list[EntityOut | EdgeOut] = []
    seen: set[tuple] = set()

    def add(item: EntityOut | EdgeOut) -> None:
        key = (type(item).__name__, *(vars(item)[k] for k in sorted(vars(item)) if k not in {"attrs", "label"}))
        if key not in seen:
            seen.add(key)
            out.append(item)

    for r in rows:
        ip = r["ip"]
        add(EntityOut("ip", ip))
        try:
            addr = ipaddress.ip_address(ip)
            for e, net in nets:
                if addr in net:
                    add(EdgeOut("netblock", e.value, "ip", ip, "contains"))
        except ValueError:
            pass
        if r["hostname"]:
            src = by_value.get(r["hostname"])
            htype = src.type if src is not None and src.type in {"domain", "host"} else "host"
            add(EntityOut(htype, r["hostname"]))
            add(EdgeOut(htype, r["hostname"], "ip", ip, "resolves_to"))
        anchor_type, anchor = "ip", ip
        num, _, proto = r["port"].partition("/")
        if num.isdigit():
            anchor_type, anchor = "port", f"{ip}:{num}/{proto or 'tcp'}"
            add(EntityOut("port", anchor, f"{num}/{proto or 'tcp'}", {"state": "open"}))
            add(EdgeOut("ip", ip, "port", anchor, "has_port"))
        if not r["name"]:
            continue
        attrs = {"severity": r["severity"], "threat": r["threat"], "oid": r["oid"], "cves": ", ".join(r["cves"]),
                 "summary": r["summary"], "impact": r["impact"], "solution": r["solution"], "solution_type": r["solution_type"],
                 "qod": r["qod"], "source_tool": "openvas"}
        add(EntityOut("vulnerability", r["name"], f"[{r['threat']}] {r['name']}", {k: v for k, v in attrs.items() if v not in ("", None)}))
        add(EdgeOut(anchor_type, anchor, "vulnerability", r["name"], "has_vulnerability"))
    return out


def summary(rows: list[dict]) -> str:
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["threat"]] = counts.get(r["threat"], 0) + 1
    order = ["Critical", "High", "Medium", "Low", "Log"]
    hosts = len({r["ip"] for r in rows})
    return f"{len(rows)} findings on {hosts} host(s): " + (", ".join(f"{counts[t]} {t}" for t in order if t in counts) or "none")
