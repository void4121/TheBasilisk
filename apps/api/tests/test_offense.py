"""Attack surface, asset criticality and exploitation records (ADR 0019)."""
import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Entity
from tool_helpers import case, ent, graph


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def link(c, cid, s, t, typ, **kw):
    r = c.post(f"/api/v1/cases/{cid}/edges", json={"source": s, "target": t, "type": typ, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_criticality_patch_shows_in_graph(client):
    cid = case(client)
    h = ent(client, cid, "host", "www.example.org")
    r = client.patch(f"/api/v1/cases/{cid}/entities/{h}", json={"criticality": "high"})
    assert r.status_code == 200 and r.json()["criticality"] == "high"
    by, _ = graph(client, cid)
    assert by[("host", "www.example.org")]["criticality"] == "high"
    # clearing it
    assert client.patch(f"/api/v1/cases/{cid}/entities/{h}", json={"criticality": ""}).json()["criticality"] == ""


def test_attack_surface_aggregates_and_prioritises(client):
    cid = case(client)
    d = ent(client, cid, "domain", "acme.example")
    h = ent(client, cid, "host", "www.acme.example")
    ip = ent(client, cid, "ip", "203.0.113.5")
    p = ent(client, cid, "port", "203.0.113.5:443/tcp")
    v1 = ent(client, cid, "vulnerability", "CVE-2021-44228")
    v2 = ent(client, cid, "vulnerability", "CVE-2016-0001")
    orphan = ent(client, cid, "ip", "198.51.100.9")  # not reachable from any domain
    link(client, cid, d, h, "has_host")
    link(client, cid, h, ip, "resolves_to")
    link(client, cid, ip, p, "has_port")
    link(client, cid, ip, v1, "has_finding")
    link(client, cid, h, v2, "has_finding")
    client.patch(f"/api/v1/cases/{cid}/entities/{ip}", json={"criticality": "critical"})
    with SessionLocal() as db:
        db.get(Entity, v1).attrs = {"severity": "critical", "kev": True, "kev_ransomware": True, "epss": 0.97}
        db.get(Entity, v2).attrs = {"severity": "low", "epss": 0.01}
        db.commit()
    s = client.get(f"/api/v1/cases/{cid}/attack-surface").json()
    assert len(s["assets"]) == 1
    a = s["assets"][0]
    assert a["domain"]["value"] == "acme.example"
    assert a["hosts"] == 1 and a["ips"] == 1 and a["urls"] == 0
    assert any("203.0.113.5:443/tcp" in svc for svc in a["services"])
    assert a["criticality"] == "critical"
    assert len(a["vulns"]) == 2
    assert s["priority"][0]["value"] == "CVE-2021-44228"
    assert s["priority"][0]["kev"] and s["priority"][0]["ransomware"]
    assert s["priority"][0]["priority"] > s["priority"][1]["priority"]
    assert s["counts"]["critical"] == 1
    assert s["unassigned"] >= 1  # the orphan IP
    assert str(orphan)  # (kept to show intent)


def test_exploit_crud(client):
    cid = case(client)
    v = ent(client, cid, "vulnerability", "CVE-2021-44228")
    x = client.post(f"/api/v1/cases/{cid}/exploits", json={
        "title": "Log4Shell on gateway", "entity_id": v, "target": "https://gw.acme", "tool": "metasploit",
        "technique": "CVE-2021-44228", "candidates": [{"title": "EDB entry", "ref": "EDB-50592"}]}).json()
    assert x["status"] == "planned" and x["entity_id"] == v and x["candidates"][0]["ref"] == "EDB-50592"
    upd = client.patch(f"/api/v1/cases/{cid}/exploits/{x['id']}", json={"status": "succeeded", "outcome": "shell as www-data"}).json()
    assert upd["status"] == "succeeded" and upd["outcome"] == "shell as www-data"
    assert len(client.get(f"/api/v1/cases/{cid}/exploits").json()) == 1
    cleared = client.patch(f"/api/v1/cases/{cid}/exploits/{x['id']}", json={"clear_entity": True}).json()
    assert cleared["entity_id"] is None
    assert client.delete(f"/api/v1/cases/{cid}/exploits/{x['id']}").status_code == 200
    assert client.get(f"/api/v1/cases/{cid}/exploits").json() == []
    # 404 for an exploit of another case
    assert client.patch(f"/api/v1/cases/{cid}/exploits/999999", json={"status": "failed"}).status_code == 404


def test_report_has_findings_and_exploitation(client):
    cid = case(client)
    d = ent(client, cid, "domain", "acme.example")
    v = ent(client, cid, "vulnerability", "CVE-2021-44228")
    link(client, cid, d, v, "has_finding")
    client.post(f"/api/v1/cases/{cid}/exploits", json={"title": "Log4Shell", "technique": "CVE-2021-44228"})
    html = client.get(f"/api/v1/cases/{cid}/report?format=html").text
    assert "Attack surface" in html and "Priority findings" in html and "Exploitation" in html and "Log4Shell" in html
