# 0003 - Alembic migrations, SQLite pragmas, job retention

Date: 2026-12-20 · Status: accepted

## Context
Upcoming phases add tables (users, settings, notes, scans...). `create_all` cannot alter existing tables,
and real databases now exist (the owner's dev machine and Kali).

## Decision
- Alembic, migrations in `apps/api/migrations/versions/NNNN_slug.py`, numbered sequentially.
  `init_db()` runs `upgrade head` at startup. A DB created by the old `create_all` (has `cases`, no
  `alembic_version`) is stamped as `0001` (= that exact schema) first, so existing data is kept.
- `make migration m="..."` autogenerates the next revision; `render_as_batch=True` for SQLite ALTERs.
  `tests/test_migrations.py` fails if models and migrations drift apart.
- SQLite connections set `foreign_keys=ON` (cascades now real), `journal_mode=WAL` (UI/SSE reads don't block
  job writes), `busy_timeout=5000`.
- Job history: finished jobs older than `OSINT_JOB_RETENTION_DAYS` (default 90, 0 = forever) are deleted at
  startup and every 6 hours. Queued/running jobs are never pruned.
- The sync `POST /cases/{id}/transforms/run` endpoint stays (it records a job, so it costs nothing).

## Consequences
- Every model change needs a migration in the same commit.
- WAL adds `osint.db-wal` / `osint.db-shm` files next to the DB: back up all three, or stop the app first.
