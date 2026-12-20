import os, tempfile
os.environ["OSINT_DATA_DIR"] = tempfile.mkdtemp()
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def test_flow():
    with TestClient(app) as c:
        assert c.get("/api/v1/health").json()["status"] == "ok"
        plugins = c.get("/api/v1/plugins").json()
        assert plugins[0]["id"] == "dns_basic" and not plugins[0]["error"]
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
