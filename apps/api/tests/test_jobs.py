"""Jobs: background runs, scope check, cancel, SSE replay, restart sweep."""
import asyncio
import json
import time

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.jobs import sweep_orphans
from app.main import app
from app.models import Job
from app.plugins import REGISTRY, LoadedPlugin
from app.sdk import EntityOut, LogLine, transform


@transform(id="slow", name="Slow", input_types=["domain"], passive=True)
async def slow(inputs, options):
    for i in range(1000):
        yield LogLine(f"tick {i}")
        await asyncio.sleep(0.01)


@transform(id="chatty", name="Chatty", input_types=["domain"], passive=True)
async def chatty(inputs, options):
    for i in range(120):  # > one flush batch, so replay mixes DB rows and in-memory lines
        yield LogLine(f"line {i}", "stderr" if i % 2 else "stdout")
    yield EntityOut("host", "www." + inputs[0].value)


def _install_test_plugin() -> None:
    p = LoadedPlugin("testkit", "Test kit", "0", "")
    p.transforms = {"slow": (slow._transform_meta, slow), "chatty": (chatty._transform_meta, chatty)}
    REGISTRY["testkit"] = p


def _setup(c: TestClient, scope: str = "") -> tuple[int, int]:
    _install_test_plugin()
    case = c.post("/api/v1/cases", json={"name": "jobs", "scope": scope}).json()
    ent = c.post(f"/api/v1/cases/{case['id']}/entities", json={"type": "domain", "value": "example.com"}).json()
    return case["id"], ent["id"]


def _wait_final(c: TestClient, job_id: int, timeout: float = 5.0) -> dict:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        job = c.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] in {"succeeded", "failed", "cancelled"}:
            return job
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} did not finish")


def _events(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if "event" in fields:
            out.append((fields["event"], json.loads(fields["data"])))
    return out


def test_job_runs_in_background_and_updates_graph():
    with TestClient(app) as c:
        case_id, ent_id = _setup(c)
        r = c.post(f"/api/v1/cases/{case_id}/jobs", json={"transform": "testkit.chatty", "entity_ids": [ent_id]})
        assert r.status_code == 202 and r.json()["status"] in {"queued", "running"}
        job = _wait_final(c, r.json()["id"])
        assert job["status"] == "succeeded" and job["result"]["entities_emitted"] == 1
        nodes = c.get(f"/api/v1/cases/{case_id}/graph").json()["nodes"]
        assert "www.example.com" in {n["value"] for n in nodes}
        history = c.get(f"/api/v1/cases/{case_id}/jobs").json()
        assert history[0]["id"] == job["id"] and history[0]["params"]["entity_ids"] == [ent_id]


def test_active_job_outside_scope_is_refused():
    with TestClient(app) as c:
        case_id, ent_id = _setup(c, scope="other.org")
        r = c.post(f"/api/v1/cases/{case_id}/jobs", json={"transform": "dns_basic.domain_to_ip", "entity_ids": [ent_id]})
        assert r.status_code == 403
        assert c.get(f"/api/v1/cases/{case_id}/jobs").json() == []  # nothing was started or recorded


def test_cancel_running_job():
    with TestClient(app) as c:
        case_id, ent_id = _setup(c)
        job = c.post(f"/api/v1/cases/{case_id}/jobs", json={"transform": "testkit.slow", "entity_ids": [ent_id]}).json()
        time.sleep(0.1)
        r = c.post(f"/api/v1/jobs/{job['id']}/cancel")
        assert r.status_code == 200 and r.json()["status"] == "cancelled"
        assert c.post(f"/api/v1/jobs/{job['id']}/cancel").status_code == 409


def test_stream_replays_ordered_logs_then_status():
    with TestClient(app) as c:
        case_id, ent_id = _setup(c)
        job = c.post(f"/api/v1/cases/{case_id}/jobs", json={"transform": "testkit.chatty", "entity_ids": [ent_id]}).json()
        _wait_final(c, job["id"])
        events = _events(c.get(f"/api/v1/jobs/{job['id']}/stream").text)
        logs = [d for e, d in events if e == "log"]
        assert [d["seq"] for d in logs] == list(range(1, len(logs) + 1))
        assert any(d["stream"] == "stderr" for d in logs) and any(d["stream"] == "result" for d in logs)
        assert events[-1][0] == "status" and events[-1][1]["status"] == "succeeded"
        resumed = _events(c.get(f"/api/v1/jobs/{job['id']}/stream", headers={"Last-Event-ID": "100"}).text)
        assert [d["seq"] for e, d in resumed if e == "log"] == list(range(101, len(logs) + 1))


def test_live_stream_follows_running_job():
    with TestClient(app) as c:
        case_id, ent_id = _setup(c)
        job = c.post(f"/api/v1/cases/{case_id}/jobs", json={"transform": "testkit.slow", "entity_ids": [ent_id]}).json()
        seen = []
        with c.stream("GET", f"/api/v1/jobs/{job['id']}/stream") as r:
            for line in r.iter_lines():
                if line.startswith("data: ") and "tick 5" in line:
                    c.post(f"/api/v1/jobs/{job['id']}/cancel")
                if line.startswith("event: "):
                    seen.append(line[7:])
        assert seen[-1] == "status" and seen.count("log") >= 6


def test_restart_sweep_fails_orphans():
    with TestClient(app) as c:
        case_id, _ = _setup(c)
    with SessionLocal() as db:
        db.add(Job(case_id=case_id, target="testkit.slow", status="running"))
        db.commit()
    assert sweep_orphans() >= 1
    with TestClient(app) as c:  # startup also sweeps
        jobs = c.get(f"/api/v1/cases/{case_id}/jobs").json()
        assert jobs[0]["status"] == "failed" and "restart" in jobs[0]["error"]


@transform(id="sleepy", name="Sleepy", input_types=["domain"], passive=True, timeout=0.3)
async def sleepy(inputs, options):
    await asyncio.sleep(5)
    yield LogLine("never")


def test_per_transform_timeout():
    with TestClient(app) as c:
        case_id, ent_id = _setup(c)
        REGISTRY["testkit"].transforms["sleepy"] = (sleepy._transform_meta, sleepy)
        job = c.post(f"/api/v1/cases/{case_id}/jobs", json={"transform": "testkit.sleepy", "entity_ids": [ent_id]}).json()
        job = _wait_final(c, job["id"])
        assert job["status"] == "failed" and job["error"].startswith("timed out after 0.3s")
