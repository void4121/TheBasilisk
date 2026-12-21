"""recon_tools plugin against FAKE subfinder/amass/dnsrecon/whatweb/httpx-toolkit/gowitness."""
import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.plugins import REGISTRY
from tool_helpers import FAKEBIN, case, ent, graph, run


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PATH", f"{FAKEBIN}{os.pathsep}{os.environ['PATH']}")
    with TestClient(app) as c:
        assert REGISTRY["recon_tools"].error is None, REGISTRY["recon_tools"].error
        yield c


def test_passive_subdomains(client):
    cid = case(client)
    d = ent(client, cid, "domain", "example.org")
    for t in ("subfinder", "amass"):
        job, log = run(client, cid, f"recon_tools.{t}", [d])
        assert job["status"] == "succeeded", log
    by, _ = graph(client, cid)
    assert {("host", "www.example.org"), ("host", "api.example.org"), ("host", "vpn.example.org"), ("host", "ns1.example.org")} <= set(by)
    assert not any("evil" in v for _, v in by)


def test_active_tools_are_scope_checked_and_parse(client):
    cid = case(client, scope="example.org")
    out = ent(client, cid, "domain", "other.com")
    r = client.post(f"/api/v1/cases/{cid}/jobs", json={"transform": "recon_tools.dnsrecon", "entity_ids": [out]})
    assert r.status_code == 403
    d = ent(client, cid, "domain", "example.org")
    job, log = run(client, cid, "recon_tools.dnsrecon", [d])
    assert job["status"] == "succeeded" and "ZONE TRANSFER ALLOWED" in log, log
    by, edges = graph(client, cid)
    assert by[("domain", "example.org")]["attrs"]["zone_transfer"] == "allowed"
    assert (("domain", "example.org"), ("host", "mx.example.org"), "mail_server") in edges and ("ip", "192.0.2.2") in by
    job, log = run(client, cid, "recon_tools.whatweb", [d])
    by, edges = graph(client, cid)
    assert job["status"] == "succeeded", log
    assert by[("url", "http://example.org")]["attrs"]["title"] == "Acme Home" and ("software", "WordPress 6.4") in by
    job, log = run(client, cid, "recon_tools.httpx", [d])
    by, edges = graph(client, cid)
    assert job["status"] == "succeeded", log
    assert (("url", "https://example.org"), ("software", "React"), "runs") in edges and ("ip", "192.0.2.9") in by


def test_gowitness_and_screenshot_tab(client):
    cid = case(client)
    h = ent(client, cid, "host", "www.example.org")
    job, log = run(client, cid, "recon_tools.gowitness", [h])
    assert job["status"] == "succeeded", log
    by, _ = graph(client, cid)
    assert by[("url", "http://www.example.org")]["attrs"]["screenshot"].endswith(".jpeg")
    assert by[("url", "http://www.example.org")]["attrs"]["title"] == "Fake Login"      # from --write-jsonl
    assert by[("url", "http://www.example.org")]["attrs"]["final_url"] == "http://www.example.org/login"
    assert "ERR_CONNECTION_REFUSED" in log and "retrying" not in log
    r = client.post("/api/v1/plugins/recon_tools/actions/screenshots", json={"case_id": cid, "params": {}}).json()
    assert r["total"] == 1 and r["screenshots"][0]["url"] == "http://www.example.org"
    assert r["screenshots"][0]["data"].startswith("data:image/jpeg;base64,")
