"""Entity rename, several graphs per case, break out (ADR 0016)."""
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.graph import upsert_edge
from app.main import app
from app.plugins import REGISTRY, LoadedPlugin
from app.sdk import EdgeOut, transform


@transform(id="kids", name="Kids", input_types=["domain"], passive=True)
async def kids(inputs, options):
    yield EdgeOut("domain", inputs[0].value, "host", "www." + inputs[0].value, "has_host")


def _case(c: TestClient) -> int:
    return c.post("/api/v1/cases", json={"name": "graphs"}).json()["id"]


def _add(c: TestClient, cid: int, type_: str, value: str, graph_id: int | None = None) -> int:
    return c.post(f"/api/v1/cases/{cid}/entities", json={"type": type_, "value": value, "graph_id": graph_id}).json()["id"]


def _link(cid: int, a: int, b: int) -> None:
    with SessionLocal() as db:
        upsert_edge(db, cid, a, b, "link", "test")
        db.commit()


def _graphs(c: TestClient, cid: int) -> dict[str, dict]:
    return {g["name"]: g for g in c.get(f"/api/v1/cases/{cid}/graphs").json()}


def test_rename_entity_value_and_label():
    with TestClient(app) as c:
        cid = _case(c)
        eid = _add(c, cid, "person", "New person")
        other = _add(c, cid, "person", "Jane Doe")
        url = f"/api/v1/cases/{cid}/entities/{eid}"
        r = c.patch(url, json={"value": "John Smith"}).json()
        assert r["value"] == "John Smith" and r["label"] == "John Smith"  # label followed the value
        r = c.patch(url, json={"label": "CEO"}).json()
        assert r["value"] == "John Smith" and r["label"] == "CEO"
        assert c.patch(url, json={"value": "Johnny"}).json()["label"] == "CEO"  # a real label is kept
        assert c.patch(url, json={"label": ""}).json()["label"] == "Johnny"  # empty label = show the value
        assert c.patch(url, json={"value": "Jane Doe"}).status_code == 409
        assert c.patch(url, json={"value": "  "}).status_code == 400
        assert c.patch(f"/api/v1/cases/{cid}/entities/{other + 999}", json={"label": "x"}).status_code == 404
        d = c.patch(f"/api/v1/cases/{cid}/entities/{_add(c, cid, 'domain', 'a.com')}", json={"value": "B.COM"}).json()
        assert d["value"] == "b.com"  # normalised like on create


def test_break_out_moves_only_the_private_branch():
    with TestClient(app) as c:
        cid = _case(c)
        org, dom, other, ip, port, shared = (_add(c, cid, t, v) for t, v in [
            ("organization", "Acme"), ("domain", "acme.com"), ("domain", "acme.net"),
            ("ip", "10.0.0.1"), ("port", "10.0.0.1:443"), ("ip", "10.0.0.9")])
        for a, b in [(org, dom), (org, other), (dom, ip), (ip, port), (dom, shared), (other, shared)]:
            _link(cid, a, b)
        main = _graphs(c, cid)["Main"]
        assert main["main"] and set(main["entity_ids"]) == {org, dom, other, ip, port, shared}
        r = c.post(f"/api/v1/cases/{cid}/graphs/{main['id']}/breakout", json={"entity_ids": [dom], "name": "acme.com"}).json()
        assert set(r["graph"]["entity_ids"]) == {dom, ip, port, shared} and r["moved"] == 2
        g = _graphs(c, cid)
        assert set(g["Main"]["entity_ids"]) == {org, dom, other, shared}  # root and shared ip stay in Main
        # a new entity added without a graph still shows up in Main
        loose = _add(c, cid, "email", "x@acme.com")
        assert loose in _graphs(c, cid)["Main"]["entity_ids"]
        # copy mode leaves the source alone
        r = c.post(f"/api/v1/cases/{cid}/graphs/{main['id']}/breakout", json={"entity_ids": [org], "name": "copy", "move": False}).json()
        assert r["moved"] == 0 and set(_graphs(c, cid)["Main"]["entity_ids"]) == {org, dom, other, shared, loose}
        # deleting a graph returns entities that are nowhere else to Main
        sub = _graphs(c, cid)["acme.com"]["id"]
        assert c.delete(f"/api/v1/cases/{cid}/graphs/{main['id']}").status_code == 400
        assert c.delete(f"/api/v1/cases/{cid}/graphs/{sub}").status_code == 200
        assert {ip, port} <= set(_graphs(c, cid)["Main"]["entity_ids"])


def test_jobs_and_adds_land_in_their_graph_and_remove():
    with TestClient(app) as c:
        p = LoadedPlugin("graphkit", "Graph kit", "0", "")
        p.transforms = {"kids": (kids._transform_meta, kids)}
        REGISTRY["graphkit"] = p
        cid = _case(c)
        sub = c.post(f"/api/v1/cases/{cid}/graphs", json={"name": "Side"}).json()
        dom = _add(c, cid, "domain", "side.com", sub["id"])
        g = _graphs(c, cid)
        assert dom in g["Side"]["entity_ids"] and dom not in g["Main"]["entity_ids"]
        r = c.post(f"/api/v1/cases/{cid}/transforms/run", json={"transform": "graphkit.kids", "entity_ids": [dom], "graph_id": sub["id"]})
        assert r.status_code == 200
        host = next(n["id"] for n in c.get(f"/api/v1/cases/{cid}/graph").json()["nodes"] if n["value"] == "www.side.com")
        g = _graphs(c, cid)
        assert host in g["Side"]["entity_ids"] and host not in g["Main"]["entity_ids"]
        c.post(f"/api/v1/cases/{cid}/graphs/{sub['id']}/remove", json={"ids": [host]})
        assert host in _graphs(c, cid)["Main"]["entity_ids"]  # in no graph any more: Main shows it
        other = _case(c)
        assert c.post(f"/api/v1/cases/{other}/entities", json={"type": "domain", "value": "x.com", "graph_id": sub["id"]}).status_code == 404
        assert c.post(f"/api/v1/cases/{other}/jobs", json={"transform": "graphkit.kids", "entity_ids": [dom], "graph_id": sub["id"]}).status_code == 404
