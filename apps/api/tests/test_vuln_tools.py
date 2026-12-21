"""vuln_tools plugin against FAKE nuclei/nikto/testssl.sh/searchsploit (ADR 0019)."""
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
        assert REGISTRY["vuln_tools"].error is None, REGISTRY["vuln_tools"].error
        yield c


def test_scanners_are_scope_checked(client):
    cid = case(client, scope="example.org")
    out = ent(client, cid, "domain", "notmine.com")
    for t in ("nuclei", "nikto", "testssl"):
        r = client.post(f"/api/v1/cases/{cid}/jobs", json={"transform": f"vuln_tools.{t}", "entity_ids": [out]})
        assert r.status_code == 403, f"{t} should be blocked out of scope"


def test_nuclei_findings_and_cve_value(client):
    cid = case(client, scope="example.org")
    d = ent(client, cid, "domain", "example.org")
    job, log = run(client, cid, "vuln_tools.nuclei", [d])
    assert job["status"] == "succeeded", log
    by, edges = graph(client, cid)
    # CVE finding keeps its CVE id as the value (so it merges with InternetDB CVEs); info is filtered out (default medium+)
    assert ("vulnerability", "CVE-2021-44228") in by
    assert by[("vulnerability", "CVE-2021-44228")]["attrs"]["severity"] == "critical"
    assert ("vulnerability", "tech-detect:nginx") in by
    assert not any("missing-security-header" in v for t, v in by if t == "vulnerability")
    assert (("domain", "example.org"), ("vulnerability", "CVE-2021-44228"), "has_finding") in edges


def test_nikto_and_testssl(client):
    cid = case(client, scope="example.org")
    d = ent(client, cid, "domain", "example.org")
    job, log = run(client, cid, "vuln_tools.nikto", [d])
    assert job["status"] == "succeeded", log
    by, _ = graph(client, cid)
    assert ("vulnerability", "nikto-999986") in by
    assert by[("vulnerability", "nikto-999986")]["attrs"]["url"] == "/admin/"
    job, log = run(client, cid, "vuln_tools.testssl", [d])
    assert job["status"] == "succeeded", log
    by, _ = graph(client, cid)
    assert ("vulnerability", "CVE-2014-0160") in by            # Heartbleed, from the cve field
    assert by[("vulnerability", "CVE-2014-0160")]["attrs"]["severity"] == "high"
    assert ("vulnerability", "testssl-cipher_order") in by     # MEDIUM kept
    assert not any(v == "testssl-secure_renego" for t, v in by)  # LOW dropped (floor MEDIUM)


def test_searchsploit_action_and_validation(client):
    cid = case(client)
    r = client.post("/api/v1/plugins/vuln_tools/actions/searchsploit", json={"case_id": cid, "params": {"q": "CVE-2021-44228"}})
    assert r.status_code == 200, r.text
    cands = r.json()["candidates"]
    assert cands and cands[0]["ref"] == "EDB-50592"
    assert cands[0]["url"] == "https://www.exploit-db.com/exploits/50592"
    bad = client.post("/api/v1/plugins/vuln_tools/actions/searchsploit", json={"case_id": cid, "params": {"q": "--help; rm -rf"}})
    assert bad.status_code == 400
