"""Alembic environment. Uses the app's engine (OSINT_DB_URL / data dir) and models metadata."""
from alembic import context

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.db import Base, engine


def run() -> None:
    conn = context.config.attributes.get("connection")
    if conn is None:
        with engine.connect() as conn:
            _migrate(conn)
            conn.commit()
    else:
        _migrate(conn)


def _migrate(conn) -> None:
    # render_as_batch: SQLite can't ALTER most things; batch mode copies the table instead.
    context.configure(connection=conn, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


run()
