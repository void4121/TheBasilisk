"""Per-case activity log (ADR 0018): an append-only record of who did what, printed in the report.

Routes call log() in the same transaction as the change they record. It never stores secrets or file contents,
only short human-readable descriptions ("added email jane@example.com", "rated link ... confirmed").
"""
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Activity, as_utc

MAX_DETAIL = 500


def actor(request: Request | None) -> str:
    """The logged-in username ("" when auth is disabled or there is no request)."""
    return getattr(request.state, "username", "") if request is not None else ""


def log(db: Session, case_id: int, action: str, detail: str = "", who: str = "") -> None:
    """Record an action. Does not commit: it goes in with the change it describes."""
    db.add(Activity(case_id=case_id, action=action[:40], detail=detail.replace("\n", " ")[:MAX_DETAIL], actor=who[:64]))


def entries(db: Session, case_id: int, limit: int = 1000) -> list[dict]:
    """Newest first."""
    rows = db.scalars(select(Activity).where(Activity.case_id == case_id).order_by(Activity.id.desc()).limit(limit))
    return [{"ts": as_utc(a.ts).isoformat(), "actor": a.actor, "action": a.action, "detail": a.detail} for a in rows]
