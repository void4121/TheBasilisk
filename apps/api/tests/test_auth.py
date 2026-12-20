"""Auth: first-run setup, login/logout, protection of every API route, throttling, CSRF, CLI reset."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app import auth, cli, config
from app.db import SessionLocal
from app.main import app
from app.models import User, UserSession

PW = "correct horse battery"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(config, "AUTH_DISABLED", False)
    auth.throttle._fails.clear()
    with TestClient(app) as c:
        with SessionLocal() as db:
            db.execute(delete(UserSession))
            db.execute(delete(User))
            db.commit()
        yield c


def test_password_hashing():
    h = auth.hash_password(PW)
    assert h.startswith("scrypt$") and PW not in h
    assert auth.verify_password(PW, h) and not auth.verify_password("wrong", h)
    assert not auth.verify_password(PW, "garbage")


def test_setup_login_logout_flow(client):
    assert client.get("/api/v1/auth/status").json()["setup_required"] is True
    assert client.get("/api/v1/cases").status_code == 401
    assert client.get("/api/v1/jobs/1/stream").status_code == 401
    assert client.get("/api/v1/health").status_code == 200  # public
    assert client.post("/api/v1/auth/setup", json={"username": "admin", "password": "short"}).status_code == 400
    r = client.post("/api/v1/auth/setup", json={"username": "Admin", "password": PW})
    assert r.status_code == 200 and r.json()["username"] == "admin"
    assert "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
    assert client.get("/api/v1/cases").status_code == 200
    assert client.post("/api/v1/auth/setup", json={"username": "x", "password": PW}).status_code == 409
    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/cases").status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "admin", "password": "nope"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "ADMIN", "password": PW}).status_code == 200
    assert client.get("/api/v1/auth/status").json()["user"] == {"username": "admin"}


def test_stored_session_is_hashed(client):
    client.post("/api/v1/auth/setup", json={"username": "admin", "password": PW})
    token = client.cookies.get(auth.COOKIE)
    with SessionLocal() as db:
        stored = db.query(UserSession).one().token_hash
    assert token and stored != token and len(stored) == 64


def test_login_throttle(client):
    client.post("/api/v1/auth/setup", json={"username": "admin", "password": PW})
    client.post("/api/v1/auth/logout")
    for _ in range(auth.MAX_FAILS):
        client.post("/api/v1/auth/login", json={"username": "admin", "password": "bad"})
    assert client.post("/api/v1/auth/login", json={"username": "admin", "password": PW}).status_code == 429


def test_cross_site_post_refused(client):
    client.post("/api/v1/auth/setup", json={"username": "admin", "password": PW})
    r = client.post("/api/v1/cases", json={"name": "x"}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    assert client.post("/api/v1/cases", json={"name": "x"}, headers={"Origin": "http://testserver"}).status_code == 200


def test_change_password_logs_out_other_sessions(client):
    client.post("/api/v1/auth/setup", json={"username": "admin", "password": PW})
    other = TestClient(app)
    other.post("/api/v1/auth/login", json={"username": "admin", "password": PW})
    assert other.get("/api/v1/cases").status_code == 200
    r = client.post("/api/v1/auth/password", json={"current_password": PW, "new_password": "another long one"})
    assert r.status_code == 200
    assert client.get("/api/v1/cases").status_code == 200   # got a fresh session
    assert other.get("/api/v1/cases").status_code == 401    # old sessions ended


def test_cli_reset_password(client, monkeypatch):
    client.post("/api/v1/auth/setup", json={"username": "admin", "password": PW})
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": "brand new password")
    assert cli.main(["reset-password", "admin"]) == 0
    assert cli.main(["reset-password", "ghost"]) == 1
    assert client.get("/api/v1/cases").status_code == 401  # sessions were ended
    assert client.post("/api/v1/auth/login", json={"username": "admin", "password": "brand new password"}).status_code == 200
