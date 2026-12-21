"""passive_intel people/due-diligence round two (ADR 0020), offline: mocked OpenCorporates/OpenSanctions/DoH."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app import http as apphttp, settings
from app.main import app
from app.plugins import REGISTRY
from tool_helpers import case, ent, graph, run


def handler(req: httpx.Request) -> httpx.Response:
    host, path, q = req.url.host, req.url.path, req.url.params
    if host == "api.opencorporates.com" and path.endswith("/officers/search"):
        assert q.get("api_token") == "oc-tok" and q.get("q")
        return httpx.Response(200, json={"results": {"officers": [
            {"officer": {"name": "John Smith", "position": "director", "opencorporates_url": "https://opencorporates.com/officers/1",
                         "company": {"name": "Acme Holdings Ltd", "company_number": "012345", "jurisdiction_code": "gb"}}}]}})
    if host == "api.opencorporates.com" and path.endswith("/companies/search"):
        return httpx.Response(200, json={"results": {"companies": [
            {"company": {"name": "Acme Holdings Ltd", "company_number": "012345", "jurisdiction_code": "gb",
                         "opencorporates_url": "https://opencorporates.com/companies/gb/012345", "inactive": False,
                         "incorporation_date": "2001-02-03"}}]}})
    if host == "api.opensanctions.org" and path == "/search/default":
        assert req.headers.get("authorization") == "ApiKey os-key"
        return httpx.Response(200, json={"results": [
            {"id": "ofac-123", "caption": "John A. Smith", "schema": "Person", "score": 0.91,
             "properties": {"topics": ["sanction"]}, "datasets": ["us_ofac_sdn"]}]})
    if host == "dns.google":
        return httpx.Response(200, json={"Status": 0, "Answer": [{"type": 15, "data": "10 mail.acme.example"}]} if q.get("type") == "MX" else {"Status": 0, "Answer": []})
    return httpx.Response(500, text=f"unexpected {req.url}")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(apphttp, "_transport", httpx.MockTransport(handler))
    with TestClient(app) as c:
        assert REGISTRY["passive_intel"].error is None, REGISTRY["passive_intel"].error
        yield c


def test_opencorporates_needs_token(client):
    settings.set_secret("passive_intel", "opencorporates_token", None)
    cid = case(client)
    p = ent(client, cid, "person", "John Smith")
    job, _ = run(client, cid, "passive_intel.opencorporates", [p])
    assert job["status"] == "failed" and "token" in job["error"].lower()


def test_opencorporates_person_and_company(client):
    settings.set_secret("passive_intel", "opencorporates_token", "oc-tok")
    cid = case(client)
    p = ent(client, cid, "person", "John Smith")
    job, log = run(client, cid, "passive_intel.opencorporates", [p])
    assert job["status"] == "succeeded", log
    by, edges = graph(client, cid)
    assert by[("company", "Acme Holdings Ltd")]["attrs"]["role"] == "director"
    assert (("person", "John Smith"), ("company", "Acme Holdings Ltd"), "officer_of") in edges
    co = ent(client, cid, "company", "Acme Holdings Ltd")
    job, log = run(client, cid, "passive_intel.opencorporates", [co])
    assert job["status"] == "succeeded", log
    by, edges = graph(client, cid)
    assert ("url", "https://opencorporates.com/companies/gb/012345") in by


def test_opensanctions(client):
    settings.set_secret("passive_intel", "opensanctions_api_key", "os-key")
    cid = case(client)
    p = ent(client, cid, "person", "John Smith")
    job, log = run(client, cid, "passive_intel.opensanctions", [p])
    assert job["status"] == "succeeded", log
    by, edges = graph(client, cid)
    url = "https://www.opensanctions.org/entities/ofac-123/"
    assert ("url", url) in by and by[("url", url)]["attrs"]["topics"] == "sanction"
    assert (("person", "John Smith"), ("url", url), "possible_sanctions_match") in edges


def test_likely_emails(client):
    cid = case(client)
    p = ent(client, cid, "person", "John Smith")
    d = ent(client, cid, "domain", "acme.example")
    job, log = run(client, cid, "passive_intel.likely_emails", [p, d])
    assert job["status"] == "succeeded", log
    by, edges = graph(client, cid)
    assert ("email", "john.smith@acme.example") in by
    assert ("email", "jsmith@acme.example") in by
    assert by[("email", "john.smith@acme.example")]["attrs"]["mx"] is True
    assert (("person", "John Smith"), ("email", "john.smith@acme.example"), "possible_email") in edges


def test_email_patterns_unit(client):  # client loads the plugin package
    from osint_plugin_passive_intel.people_intel import email_patterns
    pats = dict((a, p) for a, p in email_patterns("Jane Q. Doe", "x.com"))
    assert "jane.doe@x.com" in pats and "jdoe@x.com" in pats
    assert email_patterns("Cher", "x.com") == [("cher@x.com", "first")]
