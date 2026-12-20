"""OpenVAS plugin against a FAKE gvmd (tests/fixtures/fake_gvmd.py). The real gvmd is checked on Kali."""
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.plugins import REGISTRY

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
import fake_gvmd  # noqa: E402

PASSWORD = "Gvm-Pa55word-xyz"
URL = "/api/v1/plugins/openvas"


@pytest.fixture
def gvmd():
    folder = tempfile.mkdtemp(prefix="gvmd-", dir="/tmp")  # short path: Unix socket names are limited to ~100 chars
    state = fake_gvmd.State(PASSWORD)
    srv = fake_gvmd.serve(f"{folder}/gvmd.sock", state)
    yield f"{folder}/gvmd.sock", state
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def client(gvmd):
    with TestClient(app) as c:
        assert REGISTRY["openvas"].error is None, REGISTRY["openvas"].error
        r = c.put(f"{URL}/settings", json={"values": {"socket_path": gvmd[0], "username": "admin", "password": PASSWORD,
                                                       "poll_seconds": 1, "import_levels": "Low and above", "min_qod": 70}})
        assert r.status_code == 200, r.text
        yield c


def _act(c, name, case_id=None, **params):
    r = c.post(f"{URL}/actions/{name}", json={"case_id": case_id, "params": params})
    assert r.status_code == 200, r.text
    return r.json()


def _case(c, scope="192.0.2.0/24\nexample.org"):
    return c.post("/api/v1/cases", json={"name": "vas", "scope": scope}).json()["id"]


def _ent(c, cid, t, v):
    return c.post(f"/api/v1/cases/{cid}/entities", json={"type": t, "value": v}).json()["id"]


def _run(c, cid, transform, ids, options=None):
    job = c.post(f"/api/v1/cases/{cid}/jobs", json={"transform": transform, "entity_ids": ids, "options": options or {}})
    assert job.status_code == 202, job.text
    for _ in range(600):
        j = c.get(f"/api/v1/jobs/{job.json()['id']}").json()
        if j["status"] not in {"queued", "running"}:
            return j, c.get(f"/api/v1/jobs/{j['id']}/stream").text
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_status_lists_configs_and_never_leaks_password(client):
    st = _act(client, "status")
    assert st["ok"] and st["version"] == "22.4"
    assert {c["name"] for c in st["configs"]} >= {"Full and fast", "Base"}
    assert st["port_lists"][0]["name"] == "All IANA assigned TCP"
    assert PASSWORD not in client.get(f"{URL}/settings").text


def test_status_reports_login_and_socket_problems(client, gvmd):
    client.put(f"{URL}/settings", json={"values": {"password": "wrong-password"}})
    assert "login failed" in _act(client, "status")["message"]
    client.put(f"{URL}/settings", json={"values": {"socket_path": "/nonexistent/gvmd.sock"}})
    assert "gvm-start" in _act(client, "status")["message"]


def test_scan_end_to_end(client, gvmd):
    _, state = gvmd
    cid = _case(client)
    ip = _ent(client, cid, "ip", "192.0.2.10")
    net = _ent(client, cid, "netblock", "192.0.2.0/28")
    job, log = _run(client, cid, "openvas.scan", [ip, net])
    assert job["status"] == "succeeded", log
    assert PASSWORD not in log
    assert "Running: 42%" in log and "Done" in log and "3 findings on 2 host(s): 1 Critical, 1 Medium, 1 Low" in log

    target = next(c for c in state.commands if c.tag == "create_target")
    assert target.findtext("hosts") == "192.0.2.0/28,192.0.2.10"
    task = next(c for c in state.commands if c.tag == "create_task")
    assert task.find("config").get("id") == fake_gvmd.CONFIG_ID  # default "Full and fast" picked by name

    g = client.get(f"/api/v1/cases/{cid}/graph").json()
    by = {(n["type"], n["value"]): n for n in g["nodes"]}
    log4j = by[("vulnerability", "Apache Log4j Remote Code Execution (Log4Shell)")]
    assert log4j["attrs"]["cves"] == "CVE-2021-44228, CVE-2021-45046" and log4j["attrs"]["severity"] == 10.0
    assert log4j["label"].startswith("[Critical]") and "2.17.1" in log4j["attrs"]["solution"]
    assert ("port", "192.0.2.10:443/tcp") in by and ("host", "www.example.org") in by
    assert ("vulnerability", "ICMP Timestamp Detection") in by                  # low, host-level
    assert ("vulnerability", "OS Detection Consolidation and Reporting") not in by   # log level filtered
    assert ("vulnerability", "Possible guessed thing") not in by                # QoD 30 < 70
    ids = {n["id"]: (n["type"], n["value"]) for n in g["nodes"]}
    edges = {(ids[e["source"]], ids[e["target"]], e["type"]) for e in g["edges"]}
    assert (("port", "192.0.2.10:443/tcp"), ("vulnerability", "Apache Log4j Remote Code Execution (Log4Shell)"), "has_vulnerability") in edges
    assert (("ip", "192.0.2.10"), ("vulnerability", "ICMP Timestamp Detection"), "has_vulnerability") in edges
    assert (("netblock", "192.0.2.0/28"), ("ip", "192.0.2.11"), "contains") in edges


def test_scan_is_scope_checked_and_validates_targets(client):
    cid = _case(client)
    outside = _ent(client, cid, "ip", "198.51.100.7")
    r = client.post(f"/api/v1/cases/{cid}/jobs", json={"transform": "openvas.scan", "entity_ids": [outside]})
    assert r.status_code == 403
    cid2 = _case(client, scope="")
    big = _ent(client, cid2, "netblock", "10.0.0.0/8")
    job, _ = _run(client, cid2, "openvas.scan", [big])
    assert job["status"] == "failed" and "too large" in job["error"]
    ok = _ent(client, cid2, "ip", "192.0.2.10")
    job, _ = _run(client, cid2, "openvas.scan", [ok], {"config_id": "not-a-uuid"})
    assert job["status"] == "failed" and "UUID" in job["error"]


def test_cancel_stops_the_gvmd_task(client, gvmd):
    _, state = gvmd
    state.done_after = 10_000
    cid = _case(client)
    ip = _ent(client, cid, "ip", "192.0.2.10")
    job = client.post(f"/api/v1/cases/{cid}/jobs", json={"transform": "openvas.scan", "entity_ids": [ip]}).json()
    for _ in range(300):
        if any(c.tag == "start_task" for c in state.commands):
            break
        time.sleep(0.02)
    client.post(f"/api/v1/jobs/{job['id']}/cancel")
    for _ in range(300):
        if state.stopped:
            break
        time.sleep(0.02)
    assert state.stopped


def test_import_report_only_for_selected_entities(client):
    cid = _case(client, scope="")
    ip = _ent(client, cid, "ip", "192.0.2.11")
    job, log = _run(client, cid, "openvas.import_report", [ip], {"report_id": fake_gvmd.REPORT_ID})
    assert job["status"] == "succeeded", log
    vulns = {n["value"] for n in client.get(f"/api/v1/cases/{cid}/graph").json()["nodes"] if n["type"] == "vulnerability"}
    assert vulns == {"SSL/TLS: Report Weak Cipher Suites"}
    job, _ = _run(client, cid, "openvas.import_report", [ip], {"report_id": "../../etc/passwd"})
    assert job["status"] == "failed"


def test_commands_are_built_as_xml_not_strings(client, gvmd):
    """A hostile-looking (but valid) host name must arrive as text, not as markup."""
    _, state = gvmd
    cid = _case(client, scope="")
    h = _ent(client, cid, "host", "a-b.example.org")
    _run(client, cid, "openvas.scan", [h])
    target = next(c for c in state.commands if c.tag == "create_target")
    assert target.findtext("hosts") == "a-b.example.org" and target.find("hosts/*") is None
    assert all(isinstance(c, ET.Element) for c in state.commands)
