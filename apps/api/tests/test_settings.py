"""Plugin settings + secrets: manifest validation, API never returns secrets, 0600 file, masking, SDK access."""
import stat
import time

import pytest
from fastapi.testclient import TestClient

from app import config, settings
from app.main import app
from app.plugins import REGISTRY, _load_one

MANIFEST = """schema_version: 1
id: keyed
name: Keyed
version: 1
settings:
  - {key: api_key, label: API key, type: secret, help: from the vendor}
  - {key: limit, type: int, default: 50}
  - {key: mode, type: choice, choices: [fast, slow], default: fast}
  - {key: verbose, type: bool, default: false}
"""
BACKEND = '''
from app.sdk import LogLine, action, get_secret, get_setting, transform

@action(id="peek")
async def peek(params):
    return {"limit": get_setting("limit"), "mode": get_setting("mode"), "has_key": get_secret("api_key") is not None}

@transform(id="leak", name="Leak", input_types=["domain"])
async def leak(inputs, options):
    yield LogLine("calling api with key=" + (get_secret("api_key") or ""))
    raise RuntimeError("bad key " + (get_secret("api_key") or ""))
'''


@pytest.fixture
def plugin(tmp_path):
    folder = tmp_path / "keyed"
    (folder / "backend").mkdir(parents=True)
    (folder / "plugin.yaml").write_text(MANIFEST)
    (folder / "backend/transforms.py").write_text(BACKEND)
    p = _load_one(folder / "plugin.yaml")
    assert p.error is None, p.error
    return p


@pytest.mark.parametrize("raw", [
    "nope", [{"key": "Bad"}], [{"key": "a", "type": "float"}], [{"key": "a", "type": "choice"}],
    [{"key": "a"}, {"key": "a"}],
])
def test_bad_settings_rejected(raw):
    with pytest.raises(ValueError):
        settings.parse_settings(raw)


def test_settings_api_and_secret_handling(plugin):
    with TestClient(app) as c:
        REGISTRY["keyed"] = plugin
        url = "/api/v1/plugins/keyed/settings"
        view = {s["key"]: s for s in c.get(url).json()}
        assert view["limit"]["value"] == 50 and view["api_key"]["is_set"] is False
        assert c.put(url, json={"values": {"limit": "abc"}}).status_code == 400
        assert c.put(url, json={"values": {"mode": "medium"}}).status_code == 400
        assert c.put(url, json={"values": {"nope": 1}}).status_code == 400
        r = c.put(url, json={"values": {"api_key": "SUPERSECRET123", "limit": 10, "mode": "slow"}})
        assert r.status_code == 200 and "SUPERSECRET123" not in r.text
        assert "SUPERSECRET123" not in c.get(url).text and "SUPERSECRET123" not in c.get("/api/v1/plugins").text
        assert {s["key"]: s for s in r.json()}["api_key"]["is_set"] is True
        path = config.DATA_DIR / "secrets.json"
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert c.post("/api/v1/plugins/keyed/actions/peek", json={}).json() == {"limit": 10, "mode": "slow", "has_key": True}

        case = c.post("/api/v1/cases", json={"name": "mask"}).json()
        ent = c.post(f"/api/v1/cases/{case['id']}/entities", json={"type": "domain", "value": "a.com"}).json()
        job = c.post(f"/api/v1/cases/{case['id']}/jobs", json={"transform": "keyed.leak", "entity_ids": [ent["id"]]}).json()
        for _ in range(100):
            final = c.get(f"/api/v1/jobs/{job['id']}").json()
            if final["status"] != "queued" and final["status"] != "running":
                break
            time.sleep(0.02)
        stream = c.get(f"/api/v1/jobs/{job['id']}/stream").text
        assert final["status"] == "failed" and "SUPERSECRET123" not in stream + final["error"]
        assert "key=••••" in stream

        c.put(url, json={"values": {"api_key": None}})
        assert settings.get_secret("keyed", "api_key") is None


def test_plugins_cannot_read_other_plugins_settings(plugin):
    settings.set_secret("keyed", "api_key", None)
    settings.set_secret("someone_else", "api_key", "THEIRS")
    with TestClient(app) as c:
        REGISTRY["keyed"] = plugin
        # get_secret() resolves the plugin from current_run(): "keyed" sees only its own (empty) bucket
        assert c.post("/api/v1/plugins/keyed/actions/peek", json={}).json()["has_key"] is False
