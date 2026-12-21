"""nmap plugin: target validation, XML parsing, netblock scope, and a real localhost scan if nmap exists."""
import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from importlib import import_module

from app.graph import in_scope
from app.main import app
from app.plugins import load_plugins
from app.sdk import InputEntity

load_plugins()  # imports the backend as package osint_plugin_nmap
nmap = import_module("osint_plugin_nmap.transforms")
parse = import_module("osint_plugin_nmap.parse")
options = import_module("osint_plugin_nmap.options")
history = import_module("osint_plugin_nmap.history")

SAMPLE = (Path(__file__).parent / "fixtures/nmap_sample.xml").read_text()


@pytest.mark.parametrize("type_,value,expected", [
    ("ip", "192.0.2.10", ("192.0.2.10", False)),
    ("ip", "2001:db8::1", ("2001:db8::1", True)),
    ("netblock", "192.0.2.7/24", ("192.0.2.0/24", False)),
    ("domain", "Example.com", ("Example.com", False)),
])
def test_valid_targets(type_, value, expected):
    assert nmap.target_for(InputEntity(type_, value)) == expected


@pytest.mark.parametrize("type_,value", [
    ("domain", "-oN /tmp/x"), ("host", "--script=evil"), ("domain", "a b.com"), ("ip", "1.2.3"),
    ("netblock", "10.0.0.0/8"), ("netblock", "2001:db8::/64"), ("email", "a@b.com"),
])
def test_rejected_targets(type_, value):
    with pytest.raises(ValueError):
        nmap.target_for(InputEntity(type_, value))


def test_parse_xml():
    inputs = [InputEntity("domain", "scanme.example"), InputEntity("netblock", "192.0.2.0/24")]
    out = parse.parse_xml(SAMPLE, inputs)
    ents = {(o.type, o.value) for o in out if hasattr(o, "value")}
    edges = {(o.source_value, o.type, o.target_value) for o in out if hasattr(o, "target_value")}
    assert ("ip", "192.0.2.10") in ents and ("port", "192.0.2.10:22/tcp") in ents
    assert ("port", "192.0.2.10:443/tcp") not in ents          # filtered ports are skipped
    assert ("ip", "192.0.2.99") not in ents                      # down hosts are skipped
    assert ("scanme.example", "resolves_to", "192.0.2.10") in edges
    assert ("192.0.2.0/24", "contains", "192.0.2.10") in edges
    assert ("192.0.2.10", "ptr", "host10.example.net") in edges
    port = next(o for o in out if getattr(o, "value", "") == "192.0.2.10:22/tcp")
    assert port.attrs["service"] == "ssh" and port.attrs["product"] == "OpenSSH" and "9.6" in port.attrs["version"]


def test_netblock_scope():
    assert in_scope("192.0.2.0/24", "netblock", "192.0.2.128/25")
    assert not in_scope("192.0.2.0/24", "netblock", "192.0.0.0/16")
    assert not in_scope("example.com", "netblock", "192.0.2.0/24")


@pytest.mark.skipif(shutil.which("nmap") is None, reason="nmap not installed")
def test_real_quick_scan_of_localhost():
    with TestClient(app) as c:
        case = c.post("/api/v1/cases", json={"name": "nmap", "scope": "127.0.0.1"}).json()
        ent = c.post(f"/api/v1/cases/{case['id']}/entities", json={"type": "ip", "value": "127.0.0.1"}).json()
        job = c.post(f"/api/v1/cases/{case['id']}/jobs", json={"transform": "nmap.quick_scan", "entity_ids": [ent["id"]]}).json()
        for _ in range(600):
            job = c.get(f"/api/v1/jobs/{job['id']}").json()
            if job["status"] not in {"queued", "running"}:
                break
            time.sleep(0.1)
        assert job["status"] == "succeeded", job["error"]
        assert "$ nmap -T4 -F" in c.get(f"/api/v1/jobs/{job['id']}/stream").text


def test_build_args_from_catalog(monkeypatch):
    monkeypatch.setattr(options, "is_root", lambda: False)
    args, warnings, intrusive = options.build_args({"ports": "custom", "custom_ports": "22, 80,8000-8100",
                                                     "service_version": True, "timing": "T3", "max_rate": 500})
    assert args == ["-sT", "-sV", "-T3", "--max-rate", "500", "-p", "22,80,8000-8100"] and not intrusive
    args, warnings, intrusive = options.build_args({"scripts": "vuln"})
    assert "--script=vuln" in args and intrusive and warnings
    assert options.build_args({"scan_type": "ping_only", "ports": "all", "service_version": True})[0] == ["-sn", "-T4"]
    for bad in [{"evil": True}, {"timing": "T9"}, {"ports": "custom", "custom_ports": "22;id"},
                {"ports": "custom", "custom_ports": "70000"}, {"max_rate": "-1"}, {"skip_ping": "yes"},
                {"scan_type": "syn"}, {"os_detect": True}]:  # last two need root
        with pytest.raises(ValueError):
            options.build_args(bad)
    monkeypatch.setattr(options, "is_root", lambda: True)
    assert "-sS" in options.build_args({"scan_type": "syn"})[0]


def test_diff_between_scans(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "case_dir", lambda case_id: tmp_path)
    second = SAMPLE.replace('portid="22"', 'portid="2222"').replace("9.6p1", "9.7p1")
    (tmp_path / "20260101T000000Z-aaaaaaaa.xml").write_text(SAMPLE)
    (tmp_path / "20260102T000000Z-bbbbbbbb.xml").write_text(second)
    d = history.diff(1, "20260101T000000Z-aaaaaaaa", "20260102T000000Z-bbbbbbbb")
    host = d["hosts"][0]
    assert host["ip"] == "192.0.2.10" and "2222/tcp" in host["opened"] and "22/tcp" in host["closed"]
    with pytest.raises(ValueError):
        history.xml_path(1, "../../etc/passwd")


@pytest.mark.skipif(shutil.which("nmap") is None, reason="nmap not installed")
def test_custom_scan_history_and_actions():
    with TestClient(app) as c:
        case = c.post("/api/v1/cases", json={"name": "builder", "scope": "127.0.0.1"}).json()
        ent = c.post(f"/api/v1/cases/{case['id']}/entities", json={"type": "ip", "value": "127.0.0.1"}).json()
        act = lambda action_id, **p: c.post(f"/api/v1/plugins/nmap/actions/{action_id}", json={"case_id": case["id"], "params": p})
        info = next(p for p in c.get("/api/v1/plugins").json() if p["id"] == "nmap")
        assert {t["id"]: t["needs_options"] for t in info["transforms"]}["nmap.custom_scan"] is True
        cat = act("catalog").json()
        assert any(o["id"] == "scan_type" for o in cat["options"]) and "Quick (top 100)" in cat["presets"]
        sel = {"ports": "custom", "custom_ports": "1-1024", "timing": "T4", "no_dns": True}
        prev = act("preview", selection=sel, targets=["127.0.0.1"]).json()
        assert prev["command"].startswith("nmap -sT -n -T4 -p 1-1024")
        assert act("preview", selection={"timing": "T9"}).status_code == 400
        assert act("save_preset", name="My ports", selection=sel).json()["user_presets"]["My ports"] == sel
        for _ in range(2):
            job = c.post(f"/api/v1/cases/{case['id']}/jobs", json={"transform": "nmap.custom_scan", "entity_ids": [ent["id"]],
                                                                   "options": {"selection": sel, "label": "test"}}).json()
            for _ in range(600):
                job = c.get(f"/api/v1/jobs/{job['id']}").json()
                if job["status"] not in {"queued", "running"}:
                    break
                time.sleep(0.1)
            assert job["status"] == "succeeded", job["error"]
        scans = act("history").json()["scans"]
        assert len(scans) == 2 and scans[0]["label"] == "test" and scans[0]["hosts_up"] == 1
        assert act("diff", old=scans[1]["id"], new=scans[0]["id"]).status_code == 200
        assert act("diff", old="../x", new=scans[0]["id"]).status_code == 400
        act("delete_preset", name="My ports")


def test_every_builtin_preset_builds():
    """Each built-in preset must pass the builder's validation (root-only ones only fail for lack of root)."""
    from unittest import mock

    options = import_module("osint_plugin_nmap.options")
    with mock.patch.object(options, "is_root", return_value=True):
        for name, sel in options.BUILTIN_PRESETS.items():
            args, _, _ = options.build_args(sel)
            assert isinstance(args, list), name
    with mock.patch.object(options, "is_root", return_value=False):
        for name, sel in options.BUILTIN_PRESETS.items():
            if "root" in name:
                try:
                    options.build_args(sel)
                    raise AssertionError(f"{name} should need root")
                except ValueError as exc:
                    assert "root" in str(exc)
            else:
                options.build_args(sel)
