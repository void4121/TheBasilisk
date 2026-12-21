"""passive_intel extras (ADR 0017), offline: mocked web sources + FAKE exiftool."""
import os

import httpx
import pytest
from fastapi.testclient import TestClient

from app import http as apphttp
from app.main import app
from app.plugins import REGISTRY
from tool_helpers import FAKEBIN, case, ent, graph, run


def handler(req: httpx.Request) -> httpx.Response:
    host, path, q = req.url.host, req.url.path, req.url.params
    if host == "api.github.com":
        assert req.headers["authorization"] == "Bearer gh-tok3n"
        return httpx.Response(200, json={"items": [{"html_url": "https://github.com/a/b/blob/main/.env", "path": ".env",
                                                    "repository": {"full_name": "a/b"}}]})
    if host == "haveibeenpwned.com":
        return httpx.Response(200, json=[{"Name": "ExampleLeak", "Title": "Example", "BreachDate": "2020-01-01", "DataClasses": ["Emails"]}])
    if host == "web.archive.org" and path == "/cdx/search/cdx":
        assert "statuscode:200" in q.get_list("filter")
        return httpx.Response(200, json=[["timestamp", "original", "mimetype"], ["20190101000000", "https://example.org/budget.pdf", "application/pdf"]])
    if host == "web.archive.org" and path.startswith("/web/2019"):
        return httpx.Response(200, content=b"%PDF-1.4 fake")
    if host == "example-backup.s3.amazonaws.com":
        return httpx.Response(200, text="<ListBucketResult/>")
    if host == "storage.googleapis.com" and path == "/example-dev/":
        return httpx.Response(403, text="denied")
    if host.endswith(".s3.amazonaws.com") or host == "storage.googleapis.com":
        return httpx.Response(404, text="NoSuchBucket")
    if host.endswith(".blob.core.windows.net"):
        raise httpx.ConnectError("no such host")
    if host == "stat.ripe.net":
        return httpx.Response(200, json={"data": {"neighbours": [{"asn": 174, "type": "left", "power": 9}, {"asn": 6939, "type": "right", "power": 3}]}})
    if host == "rdap.apnic.net":
        return httpx.Response(200, json={"entitySearchResults": [{"handle": "ACME-AP", "networks": [{"cidr0_cidrs": [{"v4prefix": "203.0.113.0", "length": 24}]}]}]})
    if host in ("rdap.lacnic.net", "rdap.afrinic.net"):
        return httpx.Response(501, json={})
    if host == "api.first.org" and path == "/data/v1/epss":
        asked = q.get("cve", "").split(",")
        table = {"CVE-2021-44228": 0.975, "CVE-2016-0001": 0.004}
        return httpx.Response(200, json={"status": "OK", "data": [{"cve": c, "epss": table[c], "percentile": 0.9}
                                                                  for c in asked if c in table]})
    if host == "www.cisa.gov" and path.endswith("known_exploited_vulnerabilities.json"):
        return httpx.Response(200, json={"catalogVersion": "2026.12.21", "count": 1, "vulnerabilities": [
            {"cveID": "CVE-2021-44228", "dateAdded": "2021-12-10", "knownRansomwareCampaignUse": "Known"}]})
    if host == "otx.alienvault.com":
        return httpx.Response(200, json={"passive_dns": [
            {"hostname": "example.org", "address": "198.51.100.7", "record_type": "A", "first": "2018-01-01", "last": "2019-01-01"},
            {"hostname": "example.org", "address": "198.51.100.7", "record_type": "A", "first": "2017-05-01", "last": "2018-02-01"},
            {"hostname": "www.example.org", "address": "198.51.100.9", "record_type": "A"},
            {"hostname": "example.org", "address": "mail.example.org", "record_type": "MX"}]})
    return httpx.Response(500, text=f"unexpected {req.url}")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PATH", f"{FAKEBIN}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(apphttp, "_transport", httpx.MockTransport(handler))
    with TestClient(app) as c:
        assert REGISTRY["passive_intel"].error is None, REGISTRY["passive_intel"].error
        yield c


def test_code_breaches_history(client):
    cid = case(client)
    d = ent(client, cid, "domain", "example.org")
    job, _ = run(client, cid, "passive_intel.code_leaks", [d])
    assert job["status"] == "failed" and "GitHub token" in job["error"]
    client.put("/api/v1/plugins/passive_intel/settings", json={"values": {"github_token": "gh-tok3n"}})
    job, log = run(client, cid, "passive_intel.code_leaks", [d])
    assert job["status"] == "succeeded" and "gh-tok3n" not in log, log
    for t in ("hibp_domain", "dns_history"):
        job, log = run(client, cid, f"passive_intel.{t}", [d])
        assert job["status"] == "succeeded", log
    by, edges = graph(client, cid)
    assert by[("url", "https://github.com/a/b/blob/main/.env")]["attrs"]["repo"] == "a/b"
    assert (("domain", "example.org"), ("breach", "ExampleLeak"), "breached") in edges
    hist = by[("domain", "example.org")]["attrs"]["dns_history"]
    assert hist == [{"ip": "198.51.100.7", "first": "2017-05-01", "last": "2019-01-01"}] and ("ip", "198.51.100.9") not in by


def test_documents_and_metadata(client):
    cid = case(client)
    d = ent(client, cid, "domain", "example.org")
    job, log = run(client, cid, "passive_intel.archived_documents", [d])
    assert job["status"] == "succeeded", log
    by, _ = graph(client, cid)
    doc = by[("url", "https://example.org/budget.pdf")]
    assert doc["attrs"]["archived"].startswith("https://web.archive.org/web/20190101000000id_/")
    plain = ent(client, cid, "url", "https://example.org/other.pdf")
    job, log = run(client, cid, "passive_intel.document_metadata", [doc["id"], plain])
    assert job["status"] == "succeeded" and "no archived copy" in log, log
    by, edges = graph(client, cid)
    assert {("person", "Jane Doe"), ("person", "jdoe"), ("company", "Acme Corp"), ("software", "Adobe PDF Library 15.0")} <= set(by)
    assert ("person", "Microsoft Word 2016") not in by
    assert by[("url", "https://example.org/budget.pdf")]["attrs"]["Title"] == "Budget"


def test_buckets_networks(client):
    cid = case(client, scope="example.org")
    d = ent(client, cid, "domain", "example.org")
    job, log = run(client, cid, "passive_intel.cloud_buckets", [d])
    assert job["status"] == "succeeded", log
    by, _ = graph(client, cid)
    b = {v: n["attrs"]["access"] for (t, v), n in by.items() if t == "bucket"}
    assert b == {"https://example-backup.s3.amazonaws.com/": "public", "https://storage.googleapis.com/example-dev/": "private"}
    other = ent(client, cid, "domain", "acme.com")
    assert client.post(f"/api/v1/cases/{cid}/jobs", json={"transform": "passive_intel.cloud_buckets", "entity_ids": [other]}).status_code == 403
    a = ent(client, cid, "asn", "AS64500")
    job, _ = run(client, cid, "passive_intel.asn_neighbours", [a])
    by, edges = graph(client, cid)
    assert (("asn", "AS64500"), ("asn", "AS174"), "upstream") in edges and (("asn", "AS64500"), ("asn", "AS6939"), "peer") in edges
    org = ent(client, cid, "company", "Acme Corp")
    job, log = run(client, cid, "passive_intel.rir_org_search", [org])
    assert job["status"] == "succeeded" and "LACNIC" in log, log
    assert graph(client, cid)[0][("netblock", "203.0.113.0/24")]["attrs"]["registry"] == "APNIC"


def test_cve_enrich_epss_kev(client):
    cid = case(client)
    v1 = ent(client, cid, "vulnerability", "CVE-2021-44228")
    v2 = ent(client, cid, "vulnerability", "CVE-2016-0001")
    job, log = run(client, cid, "passive_intel.cve_enrich", [v1, v2])
    assert job["status"] == "succeeded", log
    by, _ = graph(client, cid)
    a1 = by[("vulnerability", "CVE-2021-44228")]["attrs"]
    assert a1["kev"] is True and a1["kev_ransomware"] is True and a1["epss_pct"] == 97.5
    a2 = by[("vulnerability", "CVE-2016-0001")]["attrs"]
    assert "kev" not in a2 and a2["epss_pct"] == 0.4
