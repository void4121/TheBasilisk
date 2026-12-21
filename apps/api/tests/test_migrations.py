"""Migrations match the models, legacy DBs are adopted, old jobs are pruned."""
import os
import subprocess
import sys
import tempfile
from datetime import timedelta

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app.db import Base, SessionLocal, engine, init_db
from app.jobs import prune_old_jobs
from app.models import Case, Job, JobLog, now


def test_models_and_migrations_agree():
    init_db()
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], f"models changed without a migration (make migration m=...): {diff}"


def test_legacy_create_all_database_is_stamped_and_upgraded():
    script = (
        "from app.db import Base, engine, init_db\n"
        "from app import models\n"
        "from sqlalchemy import text\n"
        "legacy = [Base.metadata.tables[t] for t in ('cases', 'entities', 'edges', 'jobs', 'job_logs')]\n"
        "Base.metadata.create_all(engine, tables=legacy)\n"   # what create_all() produced before migrations
        "init_db(); init_db()\n"                          # must be idempotent
        "with engine.connect() as c: print(c.execute(text('select version_num from alembic_version')).scalar())\n"
    )
    env = {**os.environ, "OSINT_DATA_DIR": tempfile.mkdtemp(), "PYTHONPATH": "."}
    out = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, check=True)
    from alembic.script import ScriptDirectory
    from alembic.config import Config
    from app.db import MIGRATIONS_DIR
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    assert out.stdout.strip() == ScriptDirectory.from_config(cfg).get_current_head()


def test_prune_old_jobs_keeps_recent_and_unfinished():
    init_db()
    with SessionLocal() as db:
        case = Case(name="prune")
        db.add(case)
        db.flush()
        old = now() - timedelta(days=100)
        old_done = Job(case_id=case.id, target="x", status="succeeded", created_at=old)
        old_running = Job(case_id=case.id, target="x", status="running", created_at=old)
        recent = Job(case_id=case.id, target="x", status="failed")
        db.add_all([old_done, old_running, recent])
        db.flush()
        db.add(JobLog(job_id=old_done.id, seq=1, stream="info", text="bye"))
        db.commit()
        ids = old_done.id, old_running.id, recent.id
    assert prune_old_jobs(30) >= 1
    assert prune_old_jobs(0) == 0  # 0 = keep forever
    with SessionLocal() as db:
        assert db.get(Job, ids[0]) is None and db.get(Job, ids[1]) and db.get(Job, ids[2])
        assert db.query(JobLog).filter(JobLog.job_id == ids[0]).count() == 0


def test_0008_upgrades_a_database_with_data():
    """A real install at 0007 (cases, entities, links, evidence) upgrades to the PI workflow columns (ADR 0018)."""
    script = (
        "from alembic import command\n"
        "from alembic.config import Config\n"
        "from sqlalchemy import text\n"
        "from app.db import MIGRATIONS_DIR, engine, init_db\n"
        "cfg = Config(); cfg.set_main_option('script_location', str(MIGRATIONS_DIR))\n"
        "with engine.begin() as conn:\n"
        "    cfg.attributes['connection'] = conn\n"
        "    command.upgrade(cfg, '0007')\n"
        "    conn.execute(text(\"insert into cases (id, name, description, scope, created_at) values (1, 'c', '', '', '2026-01-01')\"))\n"
        "    for i, v in ((1, 'a.com'), (2, 'b.com')):\n"
        "        conn.execute(text(f\"insert into entities (id, case_id, type, value, label, attrs, source, created_at) values ({i}, 1, 'domain', '{v}', '', '{{}}', 'm', '2026-01-01')\"))\n"
        "    conn.execute(text(\"insert into edges (case_id, source_id, target_id, type, source, created_at) values (1, 1, 2, 'x', 'm', '2026-01-01')\"))\n"
        "    conn.execute(text(\"insert into evidence (case_id, filename, description, size, sha256, created_at) values (1, 'f', '', 1, 'ab', '2026-01-01')\"))\n"
        "init_db()\n"
        "with engine.connect() as c:\n"
        "    print(c.execute(text('select intake from cases')).scalar(), c.execute(text('select subject from entities')).scalar(),\n"
        "          repr(c.execute(text('select confidence from edges')).scalar()), c.execute(text('select meta from evidence')).scalar())\n"
    )
    env = {**os.environ, "OSINT_DATA_DIR": tempfile.mkdtemp(), "PYTHONPATH": "."}
    out = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["{}", "0", "''", "{}"]


def test_0009_upgrades_a_database_with_data():
    """An install at 0008 upgrades to the vuln/exploit schema (ADR 0019); existing links survive the ADD COLUMN."""
    script = (
        "from alembic import command\n"
        "from alembic.config import Config\n"
        "from sqlalchemy import text\n"
        "from app.db import MIGRATIONS_DIR, engine, init_db\n"
        "cfg = Config(); cfg.set_main_option('script_location', str(MIGRATIONS_DIR))\n"
        "with engine.begin() as conn:\n"
        "    cfg.attributes['connection'] = conn\n"
        "    command.upgrade(cfg, '0008')\n"
        "    conn.execute(text(\"insert into cases (id, name, description, scope, intake, created_at) values (1, 'c', '', '', '{}', '2026-01-01')\"))\n"
        "    for i, v in ((1, 'a.com'), (2, 'b.com')):\n"
        "        conn.execute(text(f\"insert into entities (id, case_id, type, value, label, attrs, source, subject, created_at) values ({i}, 1, 'domain', '{v}', '', '{{}}', 'm', 0, '2026-01-01')\"))\n"
        "    conn.execute(text(\"insert into edges (case_id, source_id, target_id, type, source, confidence, note, created_at) values (1, 1, 2, 'x', 'm', '', '', '2026-01-01')\"))\n"
        "init_db()\n"
        "with engine.connect() as c:\n"
        "    print(repr(c.execute(text('select criticality from entities')).scalar()),\n"
        "          c.execute(text('select count(*) from edges')).scalar(),\n"
        "          c.execute(text('select count(*) from exploits')).scalar())\n"
    )
    env = {**os.environ, "OSINT_DATA_DIR": tempfile.mkdtemp(), "PYTHONPATH": "."}
    out = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["''", "1", "0"]  # criticality defaults '', the edge survived, exploits table exists
