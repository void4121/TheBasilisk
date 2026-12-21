"""EXIF metadata on evidence and the subject chronology (ADR 0020). Uses the FAKE exiftool."""
import os

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Entity
from tool_helpers import FAKEBIN, case, ent, graph


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PATH", f"{FAKEBIN}{os.pathsep}{os.environ['PATH']}")
    with TestClient(app) as c:
        yield c


def upload(c, cid, name, data, entity_id=None):
    q = f"filename={name}" + (f"&entity_id={entity_id}" if entity_id is not None else "")
    return c.put(f"/api/v1/cases/{cid}/evidence?{q}", content=data).json()


def test_exif_reads_gps_and_creates_location(client):
    cid = case(client)
    p = ent(client, cid, "person", "Jane Doe")
    ev = upload(client, cid, "photo.jpg", b"\xff\xd8\xff\xe0 GPSJPEG fake image bytes", p)
    r = client.post(f"/api/v1/cases/{cid}/evidence/{ev['id']}/metadata", json={"create_location": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["gps"]["value"] == "48.858093, 2.294694"
    assert "A. Photographer" in body["people"] and body["metadata"]["Model"] == "EOS 80D"
    assert body["created_location"]
    by, edges = graph(client, cid)
    assert ("location", "48.858093, 2.294694") in by
    assert (("person", "Jane Doe"), ("location", "48.858093, 2.294694"), "photo_location") in edges


def test_exif_on_non_image_has_no_gps(client):
    cid = case(client)
    ev = upload(client, cid, "report.pdf", b"%PDF-1.4 plain document", None)
    body = client.post(f"/api/v1/cases/{cid}/evidence/{ev['id']}/metadata", json={}).json()
    assert body["gps"] is None and body["created_location"] is None
    assert "Jane Doe" in body["people"]  # the fake exiftool's document branch


def test_subject_timeline(client):
    cid = case(client)
    jane = ent(client, cid, "person", "Jane Doe")
    client.patch(f"/api/v1/cases/{cid}/entities/{jane}", json={"subject": True})
    acct = ent(client, cid, "url", "https://github.com/jane")
    client.post(f"/api/v1/cases/{cid}/edges", json={"source": jane, "target": acct, "type": "account_of"})
    with SessionLocal() as db:
        db.get(Entity, jane).attrs = {"dob": "1980-05-01"}
        db.get(Entity, acct).attrs = {"created": "2015:03:02"}
        db.commit()
    events = client.get(f"/api/v1/cases/{cid}/subjects/{jane}/timeline").json()
    tss = [e["ts"] for e in events]
    assert "2015-03-02" in tss and "1980-05-01" in tss
    assert tss == sorted(tss, reverse=True)  # newest first
