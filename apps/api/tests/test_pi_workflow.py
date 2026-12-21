"""PI workflow (ADR 0018): subjects + dossier, link confidence, intake, activity log, web captures, reports,
breach_intel against mocked tracker APIs."""
import hashlib
import json
import os

import httpx
import pytest
from fastapi.testclient import TestClient

from app import capture, http as apphttp
from app.main import app
from app.plugins import REGISTRY
from tool_helpers import FAKEBIN, case, ent, graph, run

LIVE_ROWS = [
    {"victim": "Acme Widgets", "group": "Spirals", "domain": "acmewidgets.com", "discovered": "2026-11-02T10:00:00+00:00",
     "attackdate": "2026-10-30T00:00:00", "country": "US", "activity": "Manufacturing", "claim_url": "http://leak.onion/acme",
     "description": "secret password hunter2", "url": "https://www.ransomware.live/id/abc", "infostealer": {"employees": 3, "note": "x"}},
    {"victim": "Acme Widgets Pty", "group": "Other", "domain": "", "discovered": "2025-01-01"},   # name match only
    {"victim": "Acmeville Bakery", "group": "Spirals", "domain": "acmeville.example"},          # not a match
]
LOOK = {"groups": [], "posts": [
    {"post_title": "acmewidgets.com", "group_name": "spirals", "discovered": "2026-11-02 11:00:00", "description": "Password to the 7z is x",
     "link": "/post/acmewidgets-com", "magnet": "magnet:?xt=urn:btih:abc", "screen": "screenshots/s.png", "private": False},
    {"post_title": "Hidden", "group_name": "x", "private": True}]}


def handler(req: httpx.Request) -> httpx.Response:
    host, path = req.url.host, req.url.path
    if host == "api.ransomware.live" and path == "/v2/searchvictims/acmewidgets":
        return httpx.Response(200, json=LIVE_ROWS)
    if host == "www.ransomlook.io" and path == "/api/search":
        assert req.url.params["q"] == "acmewidgets"
        return httpx.Response(200, json=LOOK)
    if host == "api.ransomware.live" and path == "/v2/group/spirals":
        return httpx.Response(200, json={"name": "spirals", "description": "Extortion crew", "added_date": "2025-03-01",
                                         "locations": [{"fqdn": "abc.onion"}], "url": "https://www.ransomware.live/group/spirals"})
    if host == "www.ransomlook.io" and path == "/api/group/spirals":
        return httpx.Response(200, json=[{"raas": "True", "tox": "ABCDEF", "profile": ["https://research.example/spirals", "http://x.onion/"]}])
    if host == "profile.example":
        return httpx.Response(200, text="<html>Jane's profile</html>", headers={"content-type": "text/html", "set-cookie": "s=1"})
    return httpx.Response(404, text="nope")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PATH", f"{FAKEBIN}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(apphttp, "_transport", httpx.MockTransport(handler))
    with TestClient(app) as c:
        assert REGISTRY["breach_intel"].error is None, REGISTRY["breach_intel"].error
        yield c


def _link(c, cid, a, z, t, conf="", note=""):
    r = c.post(f"/api/v1/cases/{cid}/edges", json={"source": a, "target": z, "type": t, "confidence": conf, "note": note})
    assert r.status_code == 200, r.text
    return r.json()


def test_subject_dossier_confidence_and_activity(client):
    cid = case(client)
    jane = ent(client, cid, "person", "Jane Doe")
    user, acct = ent(client, cid, "username", "jdoe"), ent(client, cid, "account", "https://github.com/jdoe")
    namesake = ent(client, cid, "account", "https://x.example/jdoe")
    mail, employer = ent(client, cid, "email", "jane@acme.example"), ent(client, cid, "company", "Acme")
    far = ent(client, cid, "ip", "192.0.2.7")
    assert client.patch(f"/api/v1/cases/{cid}/entities/{jane}", json={"subject": True}).json()["subject"] is True
    _link(client, cid, jane, user, "uses", "confirmed", "same avatar")
    _link(client, cid, user, acct, "account")
    e_bad = _link(client, cid, user, namesake, "account", "ruled_out", "different person, lives in Peru")
    e_mail = _link(client, cid, jane, mail, "has_email", "possible")
    _link(client, cid, mail, employer, "works_at")
    _link(client, cid, employer, far, "hosts")   # 3 links away: not in a depth-2 dossier
    assert client.post(f"/api/v1/cases/{cid}/edges", json={"source": jane, "target": jane, "type": "x"}).status_code == 400
    assert client.post(f"/api/v1/cases/{cid}/edges", json={"source": jane, "target": user, "type": "bad;type"}).status_code == 422

    assert [s["value"] for s in client.get(f"/api/v1/cases/{cid}/subjects").json()] == ["Jane Doe"]
    d = client.get(f"/api/v1/cases/{cid}/subjects/{jane}/dossier").json()
    secs = {s["key"]: s for s in d["sections"]}
    assert [i["entity"]["value"] for i in secs["names"]["items"]] == ["jdoe"]
    assert secs["names"]["items"][0]["via"]["confidence"] == "confirmed" and secs["names"]["items"][0]["via"]["note"] == "same avatar"
    online = secs["online"]["items"]
    assert [i["entity"]["value"] for i in online] == ["https://github.com/jdoe"] and online[0]["hops"] == 2
    assert online[0]["path"] == ["Jane Doe", "jdoe", "https://github.com/jdoe"]
    assert d["ruled_out"] == 1 and "infra" not in secs and secs["orgs"]["items"][0]["hops"] == 2
    d3 = client.get(f"/api/v1/cases/{cid}/subjects/{jane}/dossier", params={"depth": 3, "include_ruled_out": True}).json()
    vals = {i["entity"]["value"] for s in d3["sections"] for i in s["items"]}
    assert {"192.0.2.7", "https://x.example/jdoe"} <= vals

    r = client.patch(f"/api/v1/cases/{cid}/edges/{e_mail['id']}", json={"confidence": "likely", "note": "on her CV"}).json()
    assert (r["confidence"], r["note"]) == ("likely", "on her CV")
    assert client.patch(f"/api/v1/cases/{cid}/edges/{e_mail['id']}", json={"confidence": "sure"}).status_code == 422
    g = client.get(f"/api/v1/cases/{cid}/graph").json()
    assert {e["confidence"] for e in g["edges"]} == {"confirmed", "", "ruled_out", "likely"}
    assert client.delete(f"/api/v1/cases/{cid}/edges/{e_bad['id']}").status_code == 200

    acts = client.get(f"/api/v1/cases/{cid}/activity").json()
    kinds = [a["action"] for a in acts]
    assert kinds[-1] == "case.create" and "subject" in kinds and kinds.count("link.add") == 6 and kinds[0] == "link.delete"
    assert any("likely (on her CV)" in a["detail"] for a in acts if a["action"] == "link.rate")


def test_intake_and_reports(client):
    intake = {"client": "Smith & Partners LLP", "case_ref": "SP-2026-14", "purpose": "Locate witness",
              "legal_basis": "Litigation support", "authorized_on": "2026-12-01", "retention_until": "2027-12-01",
              "restrictions": "No contact with the subject"}
    cid = client.post("/api/v1/cases", json={"name": "Witness", "intake": intake}).json()["id"]
    assert client.get("/api/v1/cases").json()[0]["intake"]["client"] == "Smith & Partners LLP"
    p = ent(client, cid, "person", "John Smith")
    client.patch(f"/api/v1/cases/{cid}/entities/{p}", json={"subject": True})
    ok, maybe, wrong = ent(client, cid, "phone", "+15550100"), ent(client, cid, "location", "Denver"), ent(client, cid, "account", "https://x.example/js")
    _link(client, cid, p, ok, "has_phone", "confirmed", "client confirmed")
    _link(client, cid, p, maybe, "lives_in", "possible")
    _link(client, cid, p, wrong, "account", "ruled_out", "namesake <b>")
    full = client.get(f"/api/v1/cases/{cid}/report").text
    assert "Smith &amp; Partners LLP" in full and "Subject: John Smith" in full and "Ruled out" in full
    assert "namesake &lt;b&gt;" in full and "Denver" in full and "Activity log" in full
    conf = client.get(f"/api/v1/cases/{cid}/report", params={"confirmed_only": True}).text
    assert "+15550100" in conf and "Denver" not in conf and "confirmed findings only" in conf
    md = client.get(f"/api/v1/cases/{cid}/report", params={"format": "md"}).text
    assert "| Client | Smith & Partners LLP |" in md and "## Subject: John Smith" in md and "| confirmed | client confirmed |" in md
    assert [a["action"] for a in client.get(f"/api/v1/cases/{cid}/activity").json()][:3] == ["report"] * 3
    client.put(f"/api/v1/cases/{cid}", json={"name": "Witness", "intake": {**intake, "client": "Other"}})
    assert client.get(f"/api/v1/cases/{cid}/activity").json()[0]["detail"] == "changed intake"


def test_web_capture(client, monkeypatch):
    cid = case(client)
    acct = ent(client, cid, "account", "https://profile.example/jane")
    r = client.post(f"/api/v1/cases/{cid}/captures", json={"url": "https://profile.example/jane", "entity_id": acct, "note": "profile"})
    assert r.status_code == 200, r.text
    files = {e["meta"]["part"]: e for e in r.json()}
    assert set(files) == {"html", "screenshot", "manifest"} and all(e["entity_id"] == acct for e in files.values())
    assert files["html"]["meta"]["status"] == 200 and files["html"]["meta"]["html_source"].startswith("chromium")
    html = client.get(f"/api/v1/cases/{cid}/evidence/{files['html']['id']}/download").content
    assert b"Rendered https://profile.example/jane" in html and hashlib.sha256(html).hexdigest() == files["html"]["sha256"]
    manifest = json.loads(client.get(f"/api/v1/cases/{cid}/evidence/{files['manifest']['id']}/download").content)
    assert {f["part"]: f["sha256"] for f in manifest["files"]} == {"html": files["html"]["sha256"], "screenshot": files["screenshot"]["sha256"]}
    assert "set-cookie" not in manifest["headers"] and manifest["url"] == "https://profile.example/jane"
    # no Chromium: HTML as served + a warning; no entity given -> attached to a url entity
    monkeypatch.setattr(capture, "chromium", lambda: None)
    r = client.post(f"/api/v1/cases/{cid}/captures", json={"url": "https://profile.example/other"}).json()
    assert [e["meta"]["part"] for e in r] == ["html", "manifest"] and "Chromium is not installed" in r[1]["meta"]["warnings"][0]
    by, edges = graph(client, cid)
    assert by[("url", "https://profile.example/other")]["id"] == r[0]["entity_id"]
    assert (("account", "https://profile.example/jane"), ("url", "https://profile.example/jane"), "captured_page") not in edges  # same page
    assert client.post(f"/api/v1/cases/{cid}/captures", json={"url": "file:///etc/passwd"}).status_code == 422
    assert client.post(f"/api/v1/cases/{cid}/captures", json={"url": "https://pro file.example/"}).status_code == 400
    assert any(a["action"] == "capture" and "Chromium is not installed" in a["detail"] for a in client.get(f"/api/v1/cases/{cid}/activity").json())


def test_ransomware_claims_and_group(client):
    cid = case(client)
    d = ent(client, cid, "domain", "acmewidgets.com")
    job, log = run(client, cid, "breach_intel.ransomware_claims", [d])
    assert job["status"] == "succeeded", log
    by, edges = graph(client, cid)
    claim = by[("breach", "Acme Widgets [spirals]")]["attrs"]
    assert claim["match"] == "domain" and claim["country"] == "US" and claim["sector"] == "Manufacturing"
    assert claim["tracker_urls"] == ["https://www.ransomware.live/id/abc"] and claim["infostealer"] == {"employees": 3}
    assert ("breach", "Acme Widgets [spirals]") in by and ("breach", "Acme Widgets [Spirals]") not in by
    look = by[("breach", "acmewidgets.com [spirals]")]["attrs"]
    assert look["tracker_urls"] == ["https://www.ransomlook.io/post/acmewidgets-com"] and look["match"] == "domain"
    assert by[("breach", "Acme Widgets Pty [other]")]["attrs"]["match"] == "name"
    assert ("breach", "Acmeville Bakery [spirals]") not in by and ("breach", "Hidden [x]") not in by
    blob = json.dumps(client.get(f"/api/v1/cases/{cid}/graph").json())
    for bad in ("onion", "hunter2", "magnet:", "Password to", "screenshots/"):
        assert bad not in blob, bad
    assert (("domain", "acmewidgets.com"), ("breach", "Acme Widgets Pty [other]"), "name_matches_victim") in edges
    assert (("breach", "Acme Widgets [spirals]"), ("threat_actor", "spirals"), "claimed_by") in edges
    job, log = run(client, cid, "breach_intel.group_profile", [by[("threat_actor", "spirals")]["id"]])
    assert job["status"] == "succeeded", log
    prof = graph(client, cid)[0][("threat_actor", "spirals")]["attrs"]
    assert prof == {"description": "Extortion crew", "first_seen": "2025-03-01", "ransomware_live": "https://www.ransomware.live/group/spirals",
                    "raas": True, "references": ["https://research.example/spirals"]}


def test_claim_matching_and_merging():
    """Pure parser rules: match strength, case-insensitive merge across trackers, RansomLook link fallback."""
    import importlib
    parse = importlib.import_module("osint_plugin_breach_intel.parse")
    assert parse.match("company", "Acme Widgets, Inc.", "ACME WIDGETS") == "exact"
    assert parse.match("company", "Acme Widgets", "Acme Widgets Europe GmbH") == "name"
    assert parse.match("company", "Acme", "Acmeville") == ""
    assert parse.match("domain", "acme.co.uk", "Acme Ltd", "") == "name" and parse.domain_label("shop.acme.co.uk") == "acme"
    live = parse.ransomware_live([{"victim": "Acme Widgets", "group": "Spirals", "url": "https://evil.example/x"}], "company", "Acme Widgets")
    look = parse.ransomlook({"posts": [{"post_title": "acme widgets", "group_name": "spirals", "link": None}]}, "company", "Acme Widgets")
    assert live[0]["tracker_url"] == "" and look[0]["tracker_url"] == "https://www.ransomlook.io/group/spirals"
    merged = parse.merge_claims(live + look)
    assert len(merged) == 1 and merged["Acme Widgets [spirals]"]["sources"] == ["ransomlook.io", "ransomware.live"]
