"""Automation rules (ADR 0017): "when a new <type> appears in this case, run <transform> on it".

Subscribes to the `entities_added` event. Every run goes through routes/cases.py:start_transform_job, so the
scope check for active transforms applies exactly as for a click (golden rule 3). Chains stop after MAX_DEPTH
steps (a rule's results can trigger rules, theirs can't go on forever).
"""
import logging
from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import select

from . import events, jobs
from .db import SessionLocal
from .models import AutoRule, Entity, Job, now
from .plugins import find_transform
from .schemas import RunIn

log = logging.getLogger("osint.automation")
MAX_DEPTH = 3          # hand-added entity -> rule (1) -> rule (2) -> rule (3), then stop
MAX_IDS_PER_JOB = 500
MAX_JOBS_PER_EVENT = 10


def check_rule(entity_type: str, transform: str) -> str | None:
    """Why this rule can't work, or None. Transforms that need options from a tab can't be automated."""
    found = find_transform(transform)
    if not found:
        return "unknown transform"
    meta, _ = found
    if meta.needs_options:
        return "this transform needs options from its tab and can't run automatically"
    if entity_type not in meta.input_types:
        return f"{meta.name} does not take {entity_type} entities"
    return None


def _start(case_id: int, entity_ids: list[int], graph_id: int | None, depth: int) -> None:
    """Runs on the event loop (jobs are asyncio tasks)."""
    from .routes.cases import start_transform_job  # the one place transforms are started
    started = 0
    with SessionLocal() as db:
        rules = db.scalars(select(AutoRule).where(AutoRule.case_id == case_id, AutoRule.enabled.is_(True))).all()
        if not rules:
            return
        by_type: dict[str, list[int]] = defaultdict(list)
        for eid, typ in db.execute(select(Entity.id, Entity.type).where(Entity.id.in_(entity_ids), Entity.case_id == case_id)):
            by_type[typ].append(eid)
        for r in rules:
            ids = by_type.get(r.entity_type, [])[:MAX_IDS_PER_JOB]
            if not ids or started >= MAX_JOBS_PER_EVENT or check_rule(r.entity_type, r.transform):
                continue
            auto = {"rule": r.id, "depth": depth + 1}
            try:
                start_transform_job(db, case_id, RunIn(transform=r.transform, entity_ids=ids, graph_id=graph_id), auto=auto)
                started += 1
            except HTTPException as exc:  # e.g. out of scope: leave a visible trace in the Jobs panel
                db.rollback()
                db.add(Job(case_id=case_id, target=r.transform, status="failed", finished_at=now(), started_at=now(),
                           params={"entity_ids": ids, "options": {}, "graph_id": graph_id, "auto": auto},
                           error=f"automation skipped: {exc.detail}"))
                db.commit()


def on_entities_added(case_id: int, entity_ids: list[int], graph_id: int | None = None, depth: int = 0, **_: object) -> None:
    if depth >= MAX_DEPTH or not entity_ids or jobs.manager.loop is None:
        return
    jobs.manager.loop.call_soon_threadsafe(_start, case_id, list(entity_ids), graph_id, depth)


def install() -> None:
    """Called once at startup."""
    events.subscribe("entities_added", on_entities_added)
