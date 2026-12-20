"""Plugin UI host contract: manifest ui tabs, actions, current_run(), multi-file plugin backends."""
import textwrap
import time

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.plugins import REGISTRY, _load_one, parse_tabs

GOOD_BACKEND = '''
from app.sdk import LogLine, action, current_run, transform
from .helper import shout          # relative import: plugin backends may span several files

@action(id="echo")
async def echo(params):
    if params.get("bad"):
        raise ValueError("bad input")
    if params.get("boom"):
        raise RuntimeError("kaboom")
    ctx = current_run()
    return {"shout": shout(params.get("text", "")), "case_id": ctx.case_id, "plugin": ctx.plugin_id}

@transform(id="where", name="Where", input_types=["domain"])
async def where(inputs, options):
    ctx = current_run()
    yield LogLine(f"case={ctx.case_id} job={ctx.job_id} plugin={ctx.plugin_id}")
'''


def make_plugin(tmp_path, ui: str = "", backend: str = GOOD_BACKEND):
    folder = tmp_path / "demo"
    (folder / "backend").mkdir(parents=True)
    (folder / "plugin.yaml").write_text("schema_version: 1\nid: demo\nname: Demo\nversion: 1\n" + textwrap.dedent(ui))
    (folder / "backend/transforms.py").write_text(backend)
    (folder / "backend/helper.py").write_text("def shout(s):\n    return s.upper()\n")
    return _load_one(folder / "plugin.yaml")


def test_tabs_and_actions_load(tmp_path):
    p = make_plugin(tmp_path, """
        ui:
          tabs:
            - {id: main, title: Main, component: MainTab}
            - {id: cfg, title: Settings, component: Cfg, placement: global}
    """)
    assert p.error is None
    assert [t["placement"] for t in p.tabs] == ["case", "global"]
    assert set(p.actions) == {"echo"} and set(p.transforms) == {"where"}


@pytest.mark.parametrize("ui", [
    {"tabs": [{"id": "Bad Id", "title": "x", "component": "X"}]},
    {"tabs": [{"id": "a", "title": "", "component": "X"}]},
    {"tabs": [{"id": "a", "title": "A", "component": "not-ident"}]},
    {"tabs": [{"id": "a", "title": "A", "component": "X", "placement": "sidebar"}]},
    {"tabs": "nope"},
])
def test_bad_ui_is_rejected(ui):
    with pytest.raises(ValueError):
        parse_tabs(ui)


def test_bad_ui_marks_plugin_broken_but_does_not_raise(tmp_path):
    p = make_plugin(tmp_path, "ui: {tabs: [{id: X, title: '', component: '1'}]}\n")
    assert p.error and p.error.startswith("bad manifest")


def test_actions_and_run_context_over_http(tmp_path):
    with TestClient(app) as c:
        REGISTRY["demo"] = make_plugin(tmp_path)
        case = c.post("/api/v1/cases", json={"name": "ctx"}).json()
        url = "/api/v1/plugins/demo/actions/echo"
        r = c.post(url, json={"case_id": case["id"], "params": {"text": "hi"}})
        assert r.json() == {"shout": "HI", "case_id": case["id"], "plugin": "demo"}
        assert c.post(url, json={"params": {"bad": True}}).status_code == 400
        assert c.post(url, json={"params": {"boom": True}}).status_code == 502
        assert c.post(url, json={"case_id": 99999}).status_code == 404
        assert c.post("/api/v1/plugins/demo/actions/nope", json={}).status_code == 404
        assert c.get("/api/v1/health").status_code == 200  # still alive after plugin errors

        ent = c.post(f"/api/v1/cases/{case['id']}/entities", json={"type": "domain", "value": "a.com"}).json()
        job = c.post(f"/api/v1/cases/{case['id']}/jobs", json={"transform": "demo.where", "entity_ids": [ent["id"]]}).json()
        for _ in range(100):
            if c.get(f"/api/v1/jobs/{job['id']}").json()["status"] == "succeeded":
                break
            time.sleep(0.02)
        assert f"case={case['id']} job={job['id']} plugin=demo" in c.get(f"/api/v1/jobs/{job['id']}/stream").text


def test_dns_basic_extract_action():
    with TestClient(app) as c:
        r = c.post("/api/v1/plugins/dns_basic/actions/extract", json={"params": {
            "text": "Mail bob@Example.com, see https://foo.example.org/x. Host 10.0.0.1 net 10.1.0.0/16 and sub.test.io"}})
        got = {(e["type"], e["value"]) for e in r.json()["entities"]}
        assert {("email", "bob@example.com"), ("url", "https://foo.example.org/x"), ("ip", "10.0.0.1"),
                ("netblock", "10.1.0.0/16"), ("domain", "sub.test.io")} <= got
        assert ("domain", "example.com") not in got  # domain inside the email is not double counted
        tabs = next(p for p in c.get("/api/v1/plugins").json() if p["id"] == "dns_basic")["tabs"]
        assert tabs[0]["component"] == "BulkImport"
