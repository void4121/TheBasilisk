from fastapi.testclient import TestClient
from app.main import app


def test_flow():
    with TestClient(app) as c:
        assert c.get("/api/v1/health").json()["status"] == "ok"
        plugins = c.get("/api/v1/plugins").json()
        dns = next(p for p in plugins if p["id"] == "dns_basic")  # plugins are listed alphabetically
        assert not dns["error"] and all(not p["error"] for p in plugins)
        case = c.post("/api/v1/cases", json={"name": "t", "scope": "example.com"}).json()
        e = c.post(f"/api/v1/cases/{case['id']}/entities", json={"type": "email", "value": "Bob@Example.com"}).json()
        r = c.post(f"/api/v1/cases/{case['id']}/transforms/run",
                   json={"transform": "dns_basic.email_to_domain", "entity_ids": [e["id"]]})
        assert r.status_code == 200
        g = c.get(f"/api/v1/cases/{case['id']}/graph").json()
        assert {n["value"] for n in g["nodes"]} == {"bob@example.com", "example.com"} and len(g["edges"]) == 1
        out = c.post("/api/v1/cases", json={"name": "t2", "scope": "other.org"}).json()
        d = c.post(f"/api/v1/cases/{out['id']}/entities", json={"type": "domain", "value": "example.com"}).json()
        r = c.post(f"/api/v1/cases/{out['id']}/transforms/run",
                   json={"transform": "dns_basic.domain_to_ip", "entity_ids": [d["id"]]})
        assert r.status_code == 403  # active transform outside scope is blocked
