"""Tools page (ADR 0015): manifest `tools:` validation, listing, and installs with a stand-in command."""
import sys
import time

import pytest
from fastapi.testclient import TestClient

from app import tools
from app.main import app


def test_parse_tools_validates_names():
    ok = tools.parse_tools([{"bin": "sherlock", "apt": "sherlock", "pipx": "sherlock-project", "version_args": ["--version"]}])
    assert ok[0]["apt"] == "sherlock" and ok[0]["pipx"] == "sherlock-project"
    for bad in ([{"bin": "x; rm -rf /"}], [{"bin": "x", "apt": "evil pkg"}], [{"bin": "x", "apt": "-o=APT::x"}],
                [{"bin": "x", "pipx": "git+https://evil"}], [{"bin": "x", "version_args": ["$(id)"]}], {"bin": "x"}):
        with pytest.raises(ValueError):
            tools.parse_tools(bad)


def test_install_argv_is_fixed():
    assert tools.install_argv("apt", "nmap") == ["pkexec", "env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "nmap"]
    assert tools.install_argv("pipx", "maigret") == ["pipx", "install", "maigret"]
    with pytest.raises(ValueError):
        tools.install_argv("curl", "x")


def test_list_and_install_flow(monkeypatch):
    with TestClient(app) as c:
        r = c.get("/api/v1/tools").json()
        nmap = next(t for t in r["tools"] if t["bin"] == "nmap")
        assert nmap["plugin_id"] == "nmap" and nmap["methods"][0] == {"method": "apt", "package": "nmap", "command": "sudo apt install -y nmap"}
        # only declared tools, only declared methods
        assert c.post("/api/v1/tools/install", json={"plugin_id": "nmap", "bin": "bash", "method": "apt"}).status_code == 404
        assert c.post("/api/v1/tools/install", json={"plugin_id": "nmap", "bin": "nmap", "method": "pipx"}).status_code == 400
        assert c.post("/api/v1/tools/install", json={"plugin_id": "nmap", "bin": "nmap", "method": "snap"}).status_code == 422
        # a harmless stand-in for pkexec/apt-get
        monkeypatch.setattr(tools, "install_argv", lambda m, p: [sys.executable, "-c", f"print('installing {p}')"])
        inst = c.post("/api/v1/tools/install", json={"plugin_id": "nmap", "bin": "nmap", "method": "apt"}).json()
        for _ in range(100):
            info = c.get(f"/api/v1/tools/installs/{inst['id']}").json()
            if info["status"] != "running":
                break
            time.sleep(0.05)
        assert info["status"] == "done" and "installing nmap" in info["log"]
        assert c.get("/api/v1/tools/installs/99999").status_code == 404
