"""passive_intel plugin + app.sdk.fetch, offline: every public source is answered by an httpx.MockTransport."""
import asyncio
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app import http as apphttp
from app.main import app
from app.plugins import REGISTRY

A, CNAME, PTR, MX, TXT = 1, 5, 12, 15, 16
DNS = {  # (name, type) -> (status, [(type, data), ...])
    ("example.org", "A"): (0, [(A, "93.184.215.5")]),
    ("example.org", "MX"): (0, [(MX, "10 mail.example.org.")]),
    ("example.org", "NS"): (0, [(2, "ns1.example.org.")]),
    ("example.org", "TXT"): (0, [(TXT, '"v=spf1 ip4:93.184.215.0/26 include:_spf.google.com -all"'),
                                 (TXT, '"google-site-verification=abc"'), (TXT, '"MS=ms12345"')]),
    ("selector1._domainkey.example.org", "TXT"): (0, [(TXT, "v=DKIM1; k=rsa; p=x")]),
    ("www.example.org", "A"): (0, [(CNAME, "example-org.cdn.cloudflare.net."), (A, "104.16.1.1")]),
    ("api.example.org", "A"): (0, [(A, "93.184.215.5")]),
    ("dev.example.org", "A"): (0, [(A, "93.184.215.9")]),
    ("vpn.example.org", "A"): (0, [(A, "10.0.0.5")]),
    ("old.example.org", "A"): (3, [(CNAME, "gone-app.herokuapp.com.")]),
    ("5.215.184.93.in-addr.arpa", "PTR"): (0, [(PTR, "api.example.org.")]),
}


def handler(req: httpx.Request) -> httpx.Response:
    host, path, q = req.url.host, req.url.path, dict(req.url.params)
    if host == "dns.google":
        status, ans = DNS.get((q["name"], q["type"]), (0, []))
        return httpx.Response(200, json={"Status": status, "Answer": [{"type": t, "data": d} for t, d in ans]})
    if host == "crt.sh":
        if q.get("q") == "%.example.org":
            return httpx.Response(200, json=[{"name_value": "www.example.org\n*.example.org"}, {"name_value": "mail.example.org"},
                                             {"name_value": "evil.com"}])
        return httpx.Response(200, json=[{"name_value": "example.org"}, {"name_value": "example-corp.net"}])
    if host == "api.certspotter.com":
        return httpx.Response(200, json=[{"dns_names": ["api.example.org", "old.example.org"]}])
    if host == "api.hackertarget.com":
        return httpx.Response(200, text="dev.example.org,93.184.215.9\nvpn.example.org,10.0.0.5")
    if host == "otx.alienvault.com":
        return httpx.Response(200, json={"passive_dns": [{"hostname": "vpn.example.org"}]})
    if host == "web.archive.org":
        return httpx.Response(403, text="blocked")
    if host == "rdap.org" and path.startswith("/domain/"):
        return httpx.Response(200, json={"events": [{"eventAction": "registration", "eventDate": "2001-01-01"}],
                                         "entities": [{"roles": ["registrar"], "vcardArray": ["vcard", [["fn", {}, "text", "Example Registrar"]]]}],
                                         "nameservers": [{"ldhName": "NS1.EXAMPLE.ORG"}]})
    if host == "rdap.org" and path.startswith("/ip/"):
        return httpx.Response(200, json={"name": "EXAMPLE-NET", "country": "US", "entities": [{"vcardArray": ["vcard", [["fn", {}, "text", "Example Org"]]]}]})
    if host == "stat.ripe.net" and "prefix-overview" in path:
        if q["resource"].startswith("104.16."):
            return httpx.Response(200, json={"data": {"resource": "104.16.0.0/13", "asns": [{"asn": 13335, "holder": "CLOUDFLARENET"}]}})
        return httpx.Response(200, json={"data": {"resource": "93.184.215.0/24", "asns": [{"asn": 64500, "holder": "EXAMPLE-AS Example Org"}]}})
    if host == "stat.ripe.net" and "announced-prefixes" in path:
        return httpx.Response(200, json={"data": {"prefixes": [{"prefix": "104.16.0.0/13"}]}})
    if host == "stat.ripe.net" and "as-overview" in path:
        holder = "CLOUDFLARENET" if q["resource"] == "AS13335" else "EXAMPLE-AS Example Org"
        return httpx.Response(200, json={"data": {"holder": holder}})
    if host == "internetdb.shodan.io":
        if path == "/93.184.215.5":
            return httpx.Response(200, json={"ip": "93.184.215.5", "ports": [22, 443], "hostnames": ["api.example.org"],
                                             "cpes": ["cpe:/a:nginx:nginx"], "vulns": ["CVE-2023-44487"], "tags": ["self-signed"]})
        return httpx.Response(404, json={"detail": "No information available"})
    if host == "rdap.arin.net" and path == "/registry/entities":
        return httpx.Response(200, json={"entitySearchResults": [{"handle": "EXORG-1", "vcardArray": ["vcard", [["fn", {}, "text", "Example Org"]]]}]})
    if host == "rdap.arin.net":
        return httpx.Response(200, json={"networks": [{"cidr0_cidrs": [{"v4prefix": "198.51.100.0", "length": 24}]}], "autnums": [{"startAutnum": 64500}]})
    if host == "rest.db.ripe.net":
        return httpx.Response(404, json={})
    return httpx.Response(500, text="unexpected")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(apphttp, "_transport", httpx.MockTransport(handler))
    with TestClient(app) as c:
        assert REGISTRY["passive_intel"].error is None, REGISTRY["passive_intel"].error
        yield c


def _run(c, cid, transform, ids, options=None, expect=202):
    job = c.post(f"/api/v1/cases/{cid}/jobs", json={"transform": transform, "entity_ids": ids, "options": options or {}})
    assert job.status_code == expect, job.text
    if expect != 202:
        return None, ""
    for _ in range(1500):
        j = c.get(f"/api/v1/jobs/{job.json()['id']}").json()
        if j["status"] not in {"queued", "running"}:
            return j, c.get(f"/api/v1/jobs/{j['id']}/stream").text
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def _case(c, scope=""):
    return c.post("/api/v1/cases", json={"name": "pi", "scope": scope}).json()["id"]


def _ent(c, cid, t, v):
    return c.post(f"/api/v1/cases/{cid}/entities", json={"type": t, "value": v}).json()["id"]


def _graph(c, cid):
    g = c.get(f"/api/v1/cases/{cid}/graph").json()
    by = {(n["type"], n["value"]): n for n in g["nodes"]}
    ids = {n["id"]: (n["type"], n["value"]) for n in g["nodes"]}
    return by, {(ids[e["source"]], ids[e["target"]], e["type"]) for e in g["edges"]}


def test_footprint_pipeline(client):
    cid = _case(client)
    d = _ent(client, cid, "domain", "example.org")
    job, log = _run(client, cid, "passive_intel.footprint", [d])
    assert job["status"] == "succeeded", log
    assert "wayback: failed" in log and "crt.sh: 3 names" in log
    by, edges = _graph(client, cid)
    dom = by[("domain", "example.org")]["attrs"]
    assert dom["dmarc"] == "MISSING" and dom["registrar"] == "Example Registrar" and dom["dkim_selectors"] == "selector1"
    assert "Microsoft 365" in dom["saas_vendors"] and dom["spf_third_party"] == "_spf.google.com"
    assert by[("netblock", "93.184.215.0/26")]["attrs"]["confidence"] == "high"
    assert ("host", "evil.com") not in by                                      # not under the domain
    assert by[("host", "old.example.org")]["attrs"]["dangling_cname"] is True
    assert by[("host", "vpn.example.org")]["attrs"]["private_ip"] is True
    assert set(by[("host", "vpn.example.org")]["attrs"]["sources"].split(", ")) == {"hackertarget", "otx"}
    cf = by[("ip", "104.16.1.1")]["attrs"]
    assert cf["shared"] is True and "third-party" in cf["tags"] and "internetdb_ports" not in cf
    own = by[("ip", "93.184.215.5")]["attrs"]
    assert own["asn"] == "AS64500" and own["org"] == "Example Org" and own["ptr"] == "api.example.org"
    assert ("port", "93.184.215.5:443/tcp") in by and ("software", "cpe:/a:nginx:nginx") in by
    assert "unverified" in by[("vulnerability", "CVE-2023-44487")]["attrs"]["note"]
    assert (("ip", "93.184.215.5"), ("asn", "AS64500"), "announced_by") in edges
    assert (("host", "www.example.org"), ("host", "example-org.cdn.cloudflare.net"), "cname") in edges
    assert ("netblock", "104.16.0.0/13") in by and by[("netblock", "104.16.0.0/13")]["attrs"]["shared"] is True


def test_asn_prefixes_refuses_shared_infra(client):
    cid = _case(client)
    a = _ent(client, cid, "asn", "AS13335")
    job, log = _run(client, cid, "passive_intel.asn_prefixes", [a])
    assert job["status"] == "succeeded" and "not expanded" in log
    assert not any(t == "netblock" for t, _ in _graph(client, cid)[0])


def test_org_netblocks_and_domains(client):
    cid = _case(client)
    org = _ent(client, cid, "company", "Example Org Inc")
    job, log = _run(client, cid, "passive_intel.org_netblocks", [org])
    assert job["status"] == "succeeded", log
    by, _ = _graph(client, cid)
    assert by[("netblock", "198.51.100.0/24")]["attrs"]["confidence"] == "high" and ("asn", "AS64500") in by
    job, _ = _run(client, cid, "passive_intel.org_domains", [org])
    assert ("domain", "example-corp.net") in _graph(client, cid)[0]


def test_ip_enrich_limits(client):
    cid = _case(client)
    big = _ent(client, cid, "netblock", "93.184.214.0/23")
    job, _ = _run(client, cid, "passive_intel.ip_enrich", [big])
    assert job["status"] == "failed" and "too many" in job["error"]
    priv = _ent(client, cid, "ip", "10.1.2.3")
    job, _ = _run(client, cid, "passive_intel.ip_enrich", [priv])
    assert job["status"] == "failed" and "no public" in job["error"]


def _http_server() -> tuple[int, threading.Event]:
    started, port = threading.Event(), {}

    async def handle(r, w):
        await r.read(1024)
        w.write(b"HTTP/1.1 200 OK\r\nServer: TestServer/1.0\r\nContent-Type: text/html\r\n\r\n<html><title>Hello Probe</title></html>")
        await w.drain(); w.close()

    def run():
        loop = asyncio.new_event_loop()
        srv = loop.run_until_complete(asyncio.start_server(handle, "127.0.0.1", 0))
        port["p"] = srv.sockets[0].getsockname()[1]
        started.set()
        loop.run_forever()
    threading.Thread(target=run, daemon=True).start()
    started.wait(5)
    return port["p"], started


def test_probe_is_active_scoped_and_finds_http(client):
    cid = _case(client, scope="127.0.0.1/32")
    outside = _ent(client, cid, "ip", "192.0.2.1")
    _run(client, cid, "passive_intel.probe", [outside], expect=403)
    port, _ = _http_server()
    ip = _ent(client, cid, "ip", "127.0.0.1")
    job, log = _run(client, cid, "passive_intel.probe", [ip], {"ports": f"{port},1"})
    assert job["status"] == "succeeded", log
    by, _ = _graph(client, cid)
    p = by[("port", f"127.0.0.1:{port}/tcp")]["attrs"]
    assert p["title"] == "Hello Probe" and p["server"] == "TestServer/1.0"
    assert ("port", "127.0.0.1:1/tcp") not in by
    job, _ = _run(client, cid, "passive_intel.probe", [ip], {"ports": "0-5"})
    assert job["status"] == "failed"


def test_fetch_guard_rails(monkeypatch):
    calls = {"n": 0}

    def h(req):
        calls["n"] += 1
        if req.url.path == "/flaky" and calls["n"] < 2:
            return httpx.Response(503)
        if req.url.path == "/big":
            return httpx.Response(200, content=b"x" * 5000)
        if req.url.path == "/missing":
            return httpx.Response(404)
        return httpx.Response(200, json={"ok": True})
    monkeypatch.setattr(apphttp, "_transport", httpx.MockTransport(h))
    real_sleep = asyncio.sleep
    monkeypatch.setattr(apphttp.asyncio, "sleep", lambda s: real_sleep(0))
    run = asyncio.run
    with pytest.raises(apphttp.FetchError):
        run(apphttp.fetch("file:///etc/passwd"))
    assert run(apphttp.fetch("https://x.test/flaky")) == {"ok": True} and calls["n"] == 2
    with pytest.raises(apphttp.FetchError, match="larger"):
        run(apphttp.fetch("https://x.test/big", as_json=False, max_bytes=1000))
    assert run(apphttp.fetch("https://x.test/missing", ok_status=(200, 404))) == {}
    with pytest.raises(apphttp.FetchError) as err:
        run(apphttp.fetch("https://x.test/missing"))
    assert err.value.status == 404
