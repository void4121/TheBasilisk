"""Automation rules + event bus, entity merge, staged web restore (ADR 0017)."""
import io
import time
import zipfile

from fastapi.testclient import TestClient

from app import config, datadir
from app.main import app
from app.plugins import REGISTRY, LoadedPlugin
from app.sdk import EdgeOut, transform


@transform(id="sub", name="Sub", input_types=["domain"], passive=True)
async def sub(inputs, options):
    for e in inputs:
        yield EdgeOut("domain", e.value, "host", "www." + e.value, "has_host")


@transform(id="ip", name="Ip", input_types=["host"], passive=True)
async def to_ip(inputs, options):
    for i, e in enumerate(inputs):
        yield EdgeOut("host", e.value, "ip", f"192.0.2.{len(e.value)}", "resolves_to")


@transform(id="poke", name="Poke", input_types=["host"], passive=False)
async def poke(inputs, options):
    yield EdgeOut("host", inputs[0].value, "port", inputs[0].value + ":80", "open")


@transform(id="opts", name="Opts", input_types=["domain"], passive=True, needs_options=True)
async def opts(inputs, options):
    yield EdgeOut("domain", inputs[0].value, "host", "x." + inputs[0].value, "x")


def _install():
    p = LoadedPlugin("autokit", "Auto kit", "0", "")
    p.transforms = {m._transform_meta.id: (m._transform_meta, m) for m in (sub, to_ip, poke, opts)}
    REGISTRY["autokit"] = p


def _wait(c, cid, n, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        jobs = c.get(f"/api/v1/cases/{cid}/jobs").json()
        if len(jobs) >= n and all(j["status"] not in ("queued", "running") for j in jobs):
            time.sleep(0.15)  # a finished job may still be scheduling the next one
            jobs = c.get(f"/api/v1/cases/{cid}/jobs").json()
            if len(jobs) >= n and all(j["status"] not in ("queued", "running") for j in jobs):
                return jobs
        time.sleep(0.03)
    raise AssertionError(f"expected {n} finished jobs, got {c.get(f'/api/v1/cases/{cid}/jobs').json()}")


def test_rules_chain_and_respect_scope():
    with TestClient(app) as c:
        _install()
        cid = c.post("/api/v1/cases", json={"name": "auto", "scope": "in.com"}).json()["id"]
        base = f"/api/v1/cases/{cid}/automations"
        assert c.post(base, json={"entity_type": "domain", "transform": "autokit.opts"}).status_code == 400
        assert c.post(base, json={"entity_type": "ip", "transform": "autokit.sub"}).status_code == 400
        assert c.post(base, json={"entity_type": "domain", "transform": "nope.x"}).status_code == 400
        r1 = c.post(base, json={"entity_type": "domain", "transform": "autokit.sub"}).json()
        c.post(base, json={"entity_type": "host", "transform": "autokit.ip"})
        c.post(base, json={"entity_type": "host", "transform": "autokit.poke"})
        c.post(f"/api/v1/cases/{cid}/entities", json={"type": "domain", "value": "in.com"})
        c.post(f"/api/v1/cases/{cid}/entities", json={"type": "domain", "value": "out.com"})
        jobs = _wait(c, cid, 6)
        values = {n["value"] for n in c.get(f"/api/v1/cases/{cid}/graph").json()["nodes"]}
        assert {"www.in.com", "www.out.com", "192.0.2.10", "192.0.2.11", "www.in.com:80"} <= values
        assert "www.out.com:80" not in values                      # active rule refused outside scope
        skipped = [j for j in jobs if j["error"].startswith("automation skipped")]
        assert len(skipped) == 1 and "out of scope" in skipped[0]["error"] and skipped[0]["params"]["auto"]["depth"] == 2
        assert all(j["params"]["auto"]["depth"] in (1, 2) for j in jobs)
        # re-adding an existing entity triggers nothing; a disabled rule does nothing
        c.patch(f"{base}/{r1['id']}", json={"enabled": False})
        c.post(f"/api/v1/cases/{cid}/entities", json={"type": "domain", "value": "in.com"})
        c.post(f"/api/v1/cases/{cid}/entities", json={"type": "domain", "value": "new.com"})
        time.sleep(0.3)
        assert len(c.get(f"/api/v1/cases/{cid}/jobs").json()) == len(jobs)
        assert [r["enabled"] for r in c.get(base).json()] == [False, True, True]
        assert c.delete(f"{base}/{r1['id']}").status_code == 200 and len(c.get(base).json()) == 2


def test_rename_merge_moves_everything():
    with TestClient(app) as c:
        cid = c.post("/api/v1/cases", json={"name": "merge"}).json()["id"]
        add = lambda t, v: c.post(f"/api/v1/cases/{cid}/entities", json={"type": t, "value": v}).json()["id"]  # noqa: E731
        a, b, ip = add("person", "J. Doe"), add("person", "Jane Doe"), add("ip", "192.0.2.1")
        from app.db import SessionLocal
        from app.graph import upsert_edge
        with SessionLocal() as db:
            upsert_edge(db, cid, a, ip, "uses", "t")
            upsert_edge(db, cid, b, ip, "uses", "t")
            upsert_edge(db, cid, a, b, "same_as", "t")
            db.commit()
        c.post(f"/api/v1/cases/{cid}/notes", json={"body": "about J", "entity_id": a})
        url = f"/api/v1/cases/{cid}/entities/{a}"
        assert c.patch(url, json={"value": "Jane Doe"}).status_code == 409
        r = c.patch(url, json={"value": "Jane Doe", "merge": True})
        assert r.status_code == 200 and r.json()["id"] == b
        g = c.get(f"/api/v1/cases/{cid}/graph").json()
        assert {n["value"] for n in g["nodes"]} == {"Jane Doe", "192.0.2.1"}
        assert [(e["source"], e["target"]) for e in g["edges"]] == [(b, ip)]   # duplicate and self link dropped
        assert c.get(f"/api/v1/cases/{cid}/notes", params={"entity_id": b}).json()[0]["body"] == "about J"


def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return buf.getvalue()


def test_web_restore_is_staged_and_applied_at_start(tmp_path):
    with TestClient(app) as c:
        assert c.put("/api/v1/system/restore", content=b"not a zip").status_code == 400
        assert c.put("/api/v1/system/restore", content=_zip({"../x": b"1", "osint.db": b""})).status_code == 400
        r = c.put("/api/v1/system/restore", content=_zip({"osint.db": b"x", "plugins/a.txt": b"hi"}))
        assert r.status_code == 200 and "Restart" in r.json()["message"]
        assert c.get("/api/v1/system/data").json()["restore_pending"] is True
        pending = datadir.pending_restore_path()
        staged = pending.read_bytes()
        assert c.delete("/api/v1/system/restore").json() == {"staged": False} and not pending.exists()
    root = tmp_path / "data"
    (root / "plugins").mkdir(parents=True)
    (root / "secrets.json").write_text("{}")
    datadir.pending_restore_path(root).write_bytes(staged)
    kept = datadir.apply_pending_restore(root)
    assert (root / "plugins" / "a.txt").read_text() == "hi" and (root / "secrets.json").exists() and kept.exists()
    assert datadir.apply_pending_restore(root) is None
    datadir.pending_restore_path(root).write_bytes(b"garbage")
    assert datadir.apply_pending_restore(root) is None and datadir.pending_restore_path(root).with_suffix(".failed").exists()
    assert config.DATA_DIR.exists()
