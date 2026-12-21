"""People OSINT plugin against FAKE maigret/sherlock/holehe/theHarvester/phoneinfoga and mocked Gravatar/HIBP."""
import os

import httpx
import pytest
from fastapi.testclient import TestClient

from app import http as apphttp
from app.main import app
from app.plugins import REGISTRY
from tool_helpers import FAKEBIN, case, ent, graph, run


def handler(req: httpx.Request) -> httpx.Response:
    if req.url.host == "api.gravatar.com":
        return httpx.Response(200, json={"display_name": "Jane Doe", "location": "Berlin", "profile_url": "https://gravatar.com/jdoe",
                                         "verified_accounts": [{"service_label": "GitHub", "url": "https://github.com/jdoe"}]})
    if req.url.host == "haveibeenpwned.com":
        assert req.headers.get("hibp-api-key") == "k3y-secret"
        return httpx.Response(200, json=[{"Name": "Adobe", "Title": "Adobe", "BreachDate": "2013-10-04", "DataClasses": ["Passwords"]}])
    return httpx.Response(500)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PATH", f"{FAKEBIN}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(apphttp, "_transport", httpx.MockTransport(handler))
    with TestClient(app) as c:
        assert REGISTRY["people"].error is None, REGISTRY["people"].error
        yield c


def test_username_tools(client):
    cid = case(client)
    u = ent(client, cid, "username", "jdoe")
    job, log = run(client, cid, "people.maigret", [u])
    assert job["status"] == "succeeded", log
    by, edges = graph(client, cid)
    assert ("account", "https://github.com/jdoe") in by and ("account", "https://keybase.io/jdoe") in by
    assert ("account", "https://nope.example/jdoe") not in by                       # not claimed
    assert (("account", "https://github.com/jdoe"), ("person", "Jane Doe"), "mentions") in edges
    assert ("url", "https://janedoe.dev") in by and ("location", "Berlin") in by
    job, log = run(client, cid, "people.sherlock", [u])
    by, edges = graph(client, cid)
    assert job["status"] == "succeeded" and ("account", "https://twitter.com/jdoe") in by
    bad = ent(client, cid, "username", "-rf")
    job, log = run(client, cid, "people.sherlock", [bad])
    assert job["status"] == "failed" and "not a usable username" in job["error"]


def test_email_tools(client):
    cid = case(client)
    e = ent(client, cid, "email", "jane.doe+x@example.org")
    job, log = run(client, cid, "people.holehe", [e])
    assert job["status"] == "succeeded", log
    by, _ = graph(client, cid)
    assert by[("account", "instagram.com: jane.doe+x@example.org")]["attrs"]["recovery_hint"] == "ja****@gmail.com"
    assert ("account", "twitter.com: jane.doe+x@example.org") in by and not any(v.startswith("Email used") for _, v in by)
    job, log = run(client, cid, "people.email_profile", [e])
    by, edges = graph(client, cid)
    assert ("username", "jane.doe") in by and ("domain", "example.org") in by and ("person", "Jane Doe") in by
    assert ("account", "https://github.com/jdoe") in by
    job, _ = run(client, cid, "people.hibp_email", [e])
    assert job["status"] == "failed" and "API key" in job["error"]
    client.put("/api/v1/plugins/people/settings", json={"values": {"hibp_api_key": "k3y-secret"}})
    job, log = run(client, cid, "people.hibp_email", [e])
    assert job["status"] == "succeeded" and "k3y-secret" not in log
    assert graph(client, cid)[0][("breach", "Adobe")]["attrs"]["date"] == "2013-10-04"


def test_harvester_phone_person(client):
    cid = case(client)
    d = ent(client, cid, "domain", "example.org")
    job, log = run(client, cid, "people.harvester", [d])
    assert job["status"] == "succeeded", log
    by, edges = graph(client, cid)
    assert {("email", "jane@example.org"), ("email", "bob@example.org"), ("host", "www.example.org"), ("ip", "192.0.2.10"),
            ("person", "Jane Doe - CTO")} <= set(by)
    assert ("email", "x@other.com") not in by and ("host", "evil.com") not in by
    p = ent(client, cid, "phone", "+44 20 7946 0958")
    job, log = run(client, cid, "people.phone_info", [p])
    a = graph(client, cid)[0][("phone", "+44 20 7946 0958")]["attrs"]
    assert job["status"] == "succeeded" and a["e164"] == "+442079460958" and a["carrier"] == "BT" and a["calling_code"] == "+44"
    p2 = ent(client, cid, "phone", "020 7946 0958")
    job, _ = run(client, cid, "people.phone_info", [p2])
    assert job["status"] == "failed" and "country code" in job["error"]
    person = ent(client, cid, "person", "Rénee Q. Fôxwood")
    job, log = run(client, cid, "people.person_usernames", [person])
    by, _ = graph(client, cid)
    assert {("username", "reneefoxwood"), ("username", "renee.foxwood"), ("username", "rfoxwood")} <= set(by)


def test_parsers_tolerate_odd_input():
    import importlib
    parse = importlib.import_module("osint_plugin_people.parse")
    assert parse.maigret_report(["not a dict"]) == [] and parse.maigret_report({"x": "y"}) == []
    assert parse.found_lines(["\x1b[32m[+]\x1b[0m GitHub: https://github.com/a", "[-] nothing"]) == [{"site": "GitHub", "url": "https://github.com/a"}]
    assert parse.harvester_report(None, [], "a.com") == {"emails": [], "hosts": [], "people": [], "urls": []}
