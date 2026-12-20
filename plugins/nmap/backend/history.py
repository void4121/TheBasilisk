"""Per-case scan history (XML + small JSON metadata under data/plugins/nmap/scans/case_<id>/), user presets, diffs."""
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.sdk import plugin_data_dir

from .parse import summarize

PLUGIN_ID = "nmap"
SCAN_ID = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{8}$")
PRESET_NAME = re.compile(r"^[\w .()+-]{1,60}$")


def case_dir(case_id: int) -> Path:
    path = plugin_data_dir(PLUGIN_ID) / "scans" / f"case_{int(case_id)}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def new_scan_id() -> str:
    return f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"


def xml_path(case_id: int, scan_id: str) -> Path:
    if not SCAN_ID.match(scan_id):
        raise ValueError("bad scan id")
    return case_dir(case_id) / f"{scan_id}.xml"


def save_meta(case_id: int, scan_id: str, meta: dict[str, Any]) -> None:
    (case_dir(case_id) / f"{scan_id}.json").write_text(json.dumps(meta))


def list_scans(case_id: int) -> list[dict[str, Any]]:
    """Newest first. Each: id, time, targets, args, job_id, hosts_up, open_ports (only finished scans)."""
    out = []
    for meta_file in sorted(case_dir(case_id).glob("*.json"), reverse=True):
        scan_id = meta_file.stem
        xml = xml_path(case_id, scan_id)
        if not SCAN_ID.match(scan_id) or not xml.exists():
            continue
        meta = json.loads(meta_file.read_text())
        try:
            summary = summarize(xml.read_text(encoding="utf-8"))
        except Exception:  # an interrupted scan leaves broken XML
            continue
        out.append({**meta, "id": scan_id, "hosts_up": len(summary),
                    "open_ports": sum(len(h["ports"]) for h in summary.values())})
    return out


def diff(case_id: int, old_id: str, new_id: str) -> dict[str, Any]:
    """What changed from scan `old_id` to scan `new_id`."""
    old = summarize(xml_path(case_id, old_id).read_text(encoding="utf-8"))
    new = summarize(xml_path(case_id, new_id).read_text(encoding="utf-8"))
    hosts = []
    for ip in sorted(set(old) | set(new)):
        a, b = old.get(ip, {"ports": {}}), new.get(ip, {"ports": {}})
        opened = {p: b["ports"][p] for p in b["ports"].keys() - a["ports"].keys()}
        closed = {p: a["ports"][p] for p in a["ports"].keys() - b["ports"].keys()}
        changed = {p: {"from": a["ports"][p], "to": b["ports"][p]} for p in a["ports"].keys() & b["ports"].keys()
                   if a["ports"][p] != b["ports"][p]}
        state = "new" if ip not in old else "gone" if ip not in new else "same"
        if state != "same" or opened or closed or changed:
            hosts.append({"ip": ip, "state": state, "opened": opened, "closed": closed, "changed": changed})
    return {"old": old_id, "new": new_id, "hosts": hosts}


def _presets_file() -> Path:
    return plugin_data_dir(PLUGIN_ID) / "presets.json"


def user_presets() -> dict[str, dict[str, Any]]:
    try:
        return json.loads(_presets_file().read_text())
    except FileNotFoundError:
        return {}


def save_preset(name: str, selection: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not PRESET_NAME.match(name):
        raise ValueError("preset name: 1-60 letters, digits, spaces and . ( ) + -")
    presets = user_presets() | {name: selection}
    _presets_file().write_text(json.dumps(presets, indent=1))
    return presets


def delete_preset(name: str) -> dict[str, dict[str, Any]]:
    presets = user_presets()
    presets.pop(name, None)
    _presets_file().write_text(json.dumps(presets, indent=1))
    return presets
