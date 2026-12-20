"""recon-ng plugin against a FAKE recon-cli (tests/fixtures/fakebin). Real recon-ng is checked on Kali."""
import os
import sqlite3
import time
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app import settings
from app.config import DATA_DIR, PLUGINS_DIR
from app.main import app
from app.plugins import REGISTRY

FAKEBIN = Path(__file__).parent / "fixtures" / "fakebin"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PATH", f"{FAKEBIN}{os.pathsep}{os.environ['PATH']}")
    with TestClient(app) as c:
        assert REGISTRY["recon_ng"].error is None, REGISTRY["recon_ng"].error
        yield c


def _act(c, name, case_id=None, **params):
    r = c.post(f"/api/v1/plugins/recon_ng/actions/{name}", json={"case_id": case_id, "params": params})
    assert r.status_code == 200, r.text
    return r.json()


def _run(c, case_id, transform, ids, options=None):
    job = c.post(f"/api/v1/cases/{case_id}/jobs", json={"transform": transform, "entity_ids": ids, "options": options or {}})
    assert job.status_code == 202, job.text
    for _ in range(300):
        j = c.get(f"/api/v1/jobs/{job.json()['id']}").json()
        if j["status"] not in {"queued", "running"}:
            return j, c.get(f"/api/v1/jobs/{j['id']}/stream").text
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_key_names_match_manifest():
    from importlib import import_module

    from app.plugins import load_plugins
    load_plugins()  # the loader imports the backend as package osint_plugin_recon_ng
    cli = import_module("osint_plugin_recon_ng.cli")
    manifest = yaml.safe_load((PLUGINS_DIR / "recon_ng/plugin.yaml").read_text())
    assert sorted(cli.KEY_NAMES) == sorted(s["key"] for s in manifest["settings"] if s.get("type") == "secret")


def test_marketplace_install_and_status(client):
    case = client.post("/api/v1/cases", json={"name": "recon"}).json()
    st = _act(client, "status", case["id"])
    assert st["installed"] and st["workspace"] == f"osint_case_{case['id']}"
    assert str(DATA_DIR) in st["home"]  # private home by default
    mods = {m["path"]: m for m in _act(client, "marketplace", refresh=True)["modules"]}
    assert mods["recon/domains-hosts/shodan_hostname"]["needs_keys"] is True
    assert _act(client, "install", module="recon/domains-hosts/hackertarget")["ok"] is True
    assert _act(client, "install", module="recon/nope/none")["ok"] is False
    mods = {m["path"]: m for m in _act(client, "marketplace")["modules"]}
    assert mods["recon/domains-hosts/hackertarget"]["status"] == "installed"
    bad = client.post("/api/v1/plugins/recon_ng/actions/install", json={"params": {"module": "x; rm -rf /"}})
    assert bad.status_code == 400


def test_module_results_reach_graph_and_keys_sync(client):
    _act(client, "install", module="recon/domains-hosts/hackertarget")
    settings.set_secret("recon_ng", "shodan_api", "SHODANKEY1234")
    case = client.post("/api/v1/cases", json={"name": "r2", "scope": "example.org"}).json()
    dom = client.post(f"/api/v1/cases/{case['id']}/entities", json={"type": "domain", "value": "example.org"}).json()
    job, stream = _run(client, case["id"], "recon_ng.hackertarget", [dom["id"]])
    assert job["status"] == "succeeded", job["error"]
    assert "\x1b" not in stream and "EXAMPLE.ORG" in stream and "1 API keys available" in stream
    g = client.get(f"/api/v1/cases/{case['id']}/graph").json()
    values = {n["value"] for n in g["nodes"]}
    assert {"www.example.org", "mail.example.org", "192.0.2.10"} <= values
    # keys.db got the key from the secrets store, not via argv
    st = _act(client, "status", case["id"])
    keys = sqlite3.connect(Path(st["home"]) / ".recon-ng/keys.db").execute("SELECT name, value FROM keys").fetchall()
    assert ("shodan_api", "SHODANKEY1234") in keys
    # running again adds only new rows (diff by rowid), so counts stay consistent
    job2, _ = _run(client, case["id"], "recon_ng.hackertarget", [dom["id"]])
    assert job2["status"] == "succeeded"
    settings.set_secret("recon_ng", "shodan_api", None)


def test_generic_module_needs_scope_and_module(client):
    _act(client, "install", module="recon/domains-contacts/whois_pocs")
    case = client.post("/api/v1/cases", json={"name": "r3", "scope": "inscope.org"}).json()
    good = client.post(f"/api/v1/cases/{case['id']}/entities", json={"type": "domain", "value": "inscope.org"}).json()
    bad = client.post(f"/api/v1/cases/{case['id']}/entities", json={"type": "domain", "value": "other.org"}).json()
    r = client.post(f"/api/v1/cases/{case['id']}/jobs", json={"transform": "recon_ng.run_module", "entity_ids": [bad["id"]],
                                                              "options": {"module": "recon/domains-contacts/whois_pocs"}})
    assert r.status_code == 403
    job, _ = _run(client, case["id"], "recon_ng.run_module", [good["id"]])
    assert job["status"] == "failed" and "pick a module" in job["error"]
    job, _ = _run(client, case["id"], "recon_ng.run_module", [good["id"]], {"module": "recon/domains-contacts/whois_pocs"})
    assert job["status"] == "succeeded", job["error"]
    nodes = {(n["type"], n["value"]) for n in client.get(f"/api/v1/cases/{case['id']}/graph").json()["nodes"]}
    assert ("email", "ada@inscope.org") in nodes and ("person", "Ada Lovelace") in nodes


def test_not_installed_module_gives_clear_error(client):
    case = client.post("/api/v1/cases", json={"name": "r4"}).json()
    u = client.post(f"/api/v1/cases/{case['id']}/entities", json={"type": "username", "value": "ada"}).json()
    job, _ = _run(client, case["id"], "recon_ng.profiler", [u["id"]])
    assert job["status"] == "failed" and "not installed" in job["error"]


def test_status_when_recon_cli_missing(monkeypatch):
    monkeypatch.setenv("PATH", "/nonexistent")
    with TestClient(app) as c:
        r = c.post("/api/v1/plugins/recon_ng/actions/status", json={}).json()
        assert r["installed"] is False and "not installed" in r["message"]
