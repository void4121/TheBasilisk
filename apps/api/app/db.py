"""Database engine/session. SQLite by default; set OSINT_DB_URL for PostgreSQL.

Schema changes go through Alembic migrations in apps/api/migrations (ADR 0003); init_db applies them.
"""
from pathlib import Path

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config
from .datadir import adopt_legacy_data, apply_pending_restore

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"
BASELINE_REVISION = "0001"

if "OSINT_DATA_DIR" not in config.os.environ:
    adopt_legacy_data()  # first start after ADR 0016: bring the old <repo>/data along
if (kept := apply_pending_restore()) is not None:  # a backup uploaded in the web UI (ADR 0017)
    print(f"restored the uploaded backup; previous data kept in {kept}")
config.DATA_DIR.mkdir(parents=True, exist_ok=True)
_sqlite = config.DB_URL.startswith("sqlite")
engine = create_engine(config.DB_URL, connect_args={"check_same_thread": False} if _sqlite else {})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

if _sqlite:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")   # make ON DELETE CASCADE actually work
        cur.execute("PRAGMA journal_mode=WAL")  # readers (SSE, UI) don't block the job writer
        cur.execute("PRAGMA busy_timeout=5000")
        cur.close()


class Base(DeclarativeBase):
    pass


def get_session():
    with SessionLocal() as session:
        yield session


def init_db() -> None:
    """Bring the database schema to the latest migration (creates it on first run)."""
    from alembic import command
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        tables = set(inspect(conn).get_table_names())
        if "cases" in tables and "alembic_version" not in tables:
            command.stamp(cfg, BASELINE_REVISION)  # DB made by the pre-migration create_all()
        command.upgrade(cfg, "head")
