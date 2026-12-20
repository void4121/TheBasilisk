"""nmap plugin: target validation, XML parsing, netblock scope, and a real localhost scan if nmap exists."""
import importlib.util
import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import PLUGINS_DIR
from app.graph import in_scope
from app.main import app
from app.sdk import InputEntity

spec = importlib.util.spec_from_file_location("nmap_plugin_under_test", PLUGINS_DIR / "nmap/backend/transforms.py")
nmap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nmap)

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
    out = nmap.parse_xml(SAMPLE, inputs)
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
