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
