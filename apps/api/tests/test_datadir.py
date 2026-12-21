"""Data folder outside the repo, legacy adoption, backups, plain-text case files (ADR 0016)."""
import zipfile

import pytest
from fastapi.testclient import TestClient

from app import case_files, config, datadir
from app.db import SessionLocal
from app.main import app


def test_adopt_legacy_data_copies_once_and_keeps_the_original(tmp_path):
    old, new = tmp_path / "repo" / "data", tmp_path / "share" / "osint-platform"
    (old / "plugins" / "recon_ng").mkdir(parents=True)
    (old / "osint.db").write_bytes(b"db")
    (old / "plugins" / "recon_ng" / "mod.py").write_text("m")
    assert datadir.adopt_legacy_data(old, new)
    assert (new / "osint.db").read_bytes() == b"db" and (new / "plugins" / "recon_ng" / "mod.py").exists()
    assert (old / "osint.db").exists() and (old / datadir.MOVED_NOTE).exists()
    (new / "osint.db").write_bytes(b"newer")
    assert not datadir.adopt_legacy_data(old, new) and (new / "osint.db").read_bytes() == b"newer"


def test_backup_restore_roundtrip(tmp_path):
    root = tmp_path / "data"
    (root / "plugins" / "x").mkdir(parents=True)
    import sqlite3
    with sqlite3.connect(root / "osint.db") as db:
        db.execute("create table t(v)")
        db.execute("insert into t values ('case')")
    (root / "secrets.json").write_text('{"k": "s3cret"}')
    (root / "plugins" / "x" / "f.txt").write_text("plugin file")
    web = datadir.write_backup(tmp_path / "web.zip", include_secrets=False, root=root)
    full = datadir.write_backup(tmp_path / "full.zip", include_secrets=True, root=root)
    assert "secrets.json" not in zipfile.ZipFile(web).namelist()
    assert {"osint.db", "secrets.json", "plugins/x/f.txt"} <= set(zipfile.ZipFile(full).namelist())
    (root / "plugins" / "x" / "f.txt").write_text("changed")
    kept = datadir.restore_backup(web, root=root)
    assert (root / "plugins" / "x" / "f.txt").read_text() == "plugin file"
    assert (root / "secrets.json").read_text() == '{"k": "s3cret"}'  # keys kept from the replaced folder
    assert (kept / "plugins" / "x" / "f.txt").read_text() == "changed"
    with sqlite3.connect(root / "osint.db") as db:
        assert db.execute("select v from t").fetchone() == ("case",)
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("osint.db", "x")
        z.writestr("../../escape.txt", "x")
    with pytest.raises(ValueError):
        datadir.restore_backup(evil, root=root)


def test_api_backup_has_no_secrets_and_case_files_are_written():
    with TestClient(app) as c:
        (config.DATA_DIR / "secrets.json").write_text('{"p": {"k": "s3cret"}}')
        info = c.get("/api/v1/system/data").json()
        assert info["data_dir"] == str(config.DATA_DIR) and info["custom"]
        r = c.get("/api/v1/system/backup")
        assert r.status_code == 200 and b"s3cret" not in r.content
        cid = c.post("/api/v1/cases", json={"name": "Text Export!", "scope": "acme.com"}).json()["id"]
        c.post(f"/api/v1/cases/{cid}/entities", json={"type": "domain", "value": "acme.com"})
        c.post(f"/api/v1/cases/{cid}/notes", json={"body": "remember this"})
        case_files.flush()
        folder = case_files.cases_dir() / f"{cid}-text-export"
        text = (folder / "case.txt").read_text()
        assert "acme.com" in text and "remember this" in text and "GRAPH: Main" in text
        assert "acme.com" in (folder / "entities.csv").read_text() and (folder / "report.md").exists()
        c.put(f"/api/v1/cases/{cid}", json={"name": "Renamed", "scope": ""})
        with SessionLocal() as db:
            case_files.export_case(db, cid)
        assert not folder.exists() and (case_files.cases_dir() / f"{cid}-renamed" / "case.txt").exists()
