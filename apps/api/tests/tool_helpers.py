"""Shared helpers for plugin tests that run transforms as jobs against FAKE programs (tests/fixtures/fakebin)."""
import time
from pathlib import Path

FAKEBIN = Path(__file__).parent / "fixtures" / "fakebin"


def run(c, cid, transform, ids, options=None):
    job = c.post(f"/api/v1/cases/{cid}/jobs", json={"transform": transform, "entity_ids": ids, "options": options or {}})
    assert job.status_code == 202, job.text
    for _ in range(1500):
        j = c.get(f"/api/v1/jobs/{job.json()['id']}").json()
        if j["status"] not in {"queued", "running"}:
            return j, c.get(f"/api/v1/jobs/{j['id']}/stream").text
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def case(c, scope=""):
    return c.post("/api/v1/cases", json={"name": "t", "scope": scope}).json()["id"]


def ent(c, cid, t, v):
    return c.post(f"/api/v1/cases/{cid}/entities", json={"type": t, "value": v}).json()["id"]


def graph(c, cid):
    g = c.get(f"/api/v1/cases/{cid}/graph").json()
    by = {(n["type"], n["value"]): n for n in g["nodes"]}
    ids = {n["id"]: (n["type"], n["value"]) for n in g["nodes"]}
    return by, {(ids[e["source"]], ids[e["target"]], e["type"]) for e in g["edges"]}
