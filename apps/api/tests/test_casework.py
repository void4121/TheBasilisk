"""Notes, evidence files, timeline, reports."""
import hashlib

from fastapi.testclient import TestClient

from app import config
from app.main import app


def _case(c):
    case = c.post("/api/v1/cases", json={"name": "Op <Night> | Owl", "description": "desc", "scope": "example.com"}).json()
    ent = c.post(f"/api/v1/cases/{case['id']}/entities", json={"type": "domain", "value": "example.com"}).json()
    return case["id"], ent["id"]


def test_notes_crud_and_entity_scope():
    with TestClient(app) as c:
        cid, eid = _case(c)
        base = f"/api/v1/cases/{cid}/notes"
        n = c.post(base, json={"body": "main site", "entity_id": eid}).json()
        c.post(base, json={"body": "case-wide"})
        assert len(c.get(base).json()) == 2 and len(c.get(base, params={"entity_id": eid}).json()) == 1
        assert c.put(f"{base}/{n['id']}", json={"body": "edited"}).json()["body"] == "edited"
        other, _ = _case(c)
        assert c.post(base, json={"body": "x", "entity_id": 999999}).status_code == 404
        assert c.put(f"/api/v1/cases/{other}/notes/{n['id']}", json={"body": "x"}).status_code == 404
        c.delete(f"/api/v1/cases/{cid}/entities/{eid}")  # deleting the entity removes its notes (FK cascade)
        assert [x["body"] for x in c.get(base).json()] == ["case-wide"]


def test_evidence_upload_download_delete():
    with TestClient(app) as c:
        cid, eid = _case(c)
        base = f"/api/v1/cases/{cid}/evidence"
        data = b"<script>alert(1)</script> screenshot bytes"
        r = c.put(base, params={"filename": "../../etc/pass\nwd.html", "entity_id": eid, "description": "shot"}, content=data)
        ev = r.json()
        assert r.status_code == 200 and ev["filename"] == "pass_wd.html" and ev["sha256"] == hashlib.sha256(data).hexdigest()
        d = c.get(f"{base}/{ev['id']}/download")
        assert d.content == data and d.headers["content-type"] == "application/octet-stream"
        assert "attachment" in d.headers["content-disposition"] and d.headers["x-content-type-options"] == "nosniff"
        assert c.put(base, params={"filename": "empty.txt"}, content=b"").status_code == 400
        old = config.EVIDENCE_MAX_MB
        config.EVIDENCE_MAX_MB = 0
        try:
            assert c.put(base, params={"filename": "big.bin"}, content=b"x").status_code == 413
        finally:
            config.EVIDENCE_MAX_MB = old
        stored = config.DATA_DIR / "evidence" / f"case_{cid}" / ev["sha256"]
        assert stored.exists()
        c.delete(f"{base}/{ev['id']}")
        assert not stored.exists() and c.get(base).json() == []


def test_timeline_and_reports_escape_everything():
    with TestClient(app) as c:
        cid, eid = _case(c)
        c.post(f"/api/v1/cases/{cid}/notes", json={"body": "<img src=x onerror=alert(1)> found it", "entity_id": eid})
        c.post(f"/api/v1/cases/{cid}/entities", json={"type": "email", "value": "a|b@example.com"})
        tl = c.get(f"/api/v1/cases/{cid}/timeline").json()
        assert {e["kind"] for e in tl} >= {"entity", "note"}
        html = c.get(f"/api/v1/cases/{cid}/report").text
        assert "Op &lt;Night&gt; | Owl" in html and "<img" not in html and "&lt;img src=x" in html
        r = c.get(f"/api/v1/cases/{cid}/report")
        assert "default-src 'none'" in r.headers["content-security-policy"]
        md = c.get(f"/api/v1/cases/{cid}/report", params={"format": "md"})
        assert md.headers["content-disposition"].startswith("attachment") and "a\\|b@example.com" in md.text
        assert "## Notes" in md.text and "found it" in md.text
        assert c.get(f"/api/v1/cases/{cid}/report", params={"format": "pdf"}).status_code == 422


def test_path_and_saved_views():
    with TestClient(app) as c:
        cid, d = _case(c)
        e = c.post(f"/api/v1/cases/{cid}/entities", json={"type": "email", "value": "x@example.com"}).json()["id"]
        lone = c.post(f"/api/v1/cases/{cid}/entities", json={"type": "ip", "value": "203.0.113.9"}).json()["id"]
        c.post(f"/api/v1/cases/{cid}/transforms/run", json={"transform": "dns_basic.email_to_domain", "entity_ids": [e]})
        p = c.get(f"/api/v1/cases/{cid}/path", params={"source": d, "target": e}).json()
        assert p["found"] and p["nodes"] == [d, e] and len(p["edges"]) == 1  # direction ignored (edge is email->domain)
        assert c.get(f"/api/v1/cases/{cid}/path", params={"source": d, "target": lone}).json() == {"found": False, "nodes": [], "edges": []}
        assert c.get(f"/api/v1/cases/{cid}/path", params={"source": d, "target": 999999}).status_code == 404
        base = f"/api/v1/cases/{cid}/views"
        v = c.put(base, json={"name": "overview", "positions": {str(d): {"x": 1, "y": 2}}, "hidden_types": ["port"], "zoom": 1.5}).json()
        c.put(base, json={"name": "overview", "positions": {}, "hidden_types": []})  # same name overwrites
        views = c.get(base).json()
        assert len(views) == 1 and views[0]["id"] == v["id"] and views[0]["hidden_types"] == []
        c.delete(f"{base}/{v['id']}")
        assert c.get(base).json() == []


def test_bulk_delete_entities_only_touches_own_case():
    with TestClient(app) as c:
        cid, eid = _case(c)
        other, oid = _case(c)
        ids = [c.post(f"/api/v1/cases/{cid}/entities", json={"type": "ip", "value": f"192.0.2.{i}"}).json()["id"] for i in range(5)]
        r = c.post(f"/api/v1/cases/{cid}/entities/delete", json={"ids": [*ids[:3], oid, 999999]})
        assert r.status_code == 200 and sorted(r.json()["deleted"]) == sorted(ids[:3])
        left = {n["id"] for n in c.get(f"/api/v1/cases/{cid}/graph").json()["nodes"]}
        assert left == {eid, *ids[3:]}
        assert oid in {n["id"] for n in c.get(f"/api/v1/cases/{other}/graph").json()["nodes"]}
        assert c.post(f"/api/v1/cases/{cid}/entities/delete", json={"ids": []}).status_code == 422
