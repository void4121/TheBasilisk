"""Subject chronology (ADR 0020): dated facts about a subject on one timeline.

Collects dates from the attrs of the subject and everything in its dossier (DOB, account created, incorporation,
photo taken, first/last seen...), plus captured pages and notes on those entities. Best-effort date parsing; undated
facts are left out. Pure apart from the DB read.
"""
import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import dossier
from .models import Entity, Evidence, Note, as_utc

DATE_KEYS = ("date", "seen", "created", "added", "registered", "incorporation", "modified", "taken", "time",
             "founded", "birth", "dob", "published")
DATE_RE = re.compile(r"(\d{4})[-:/ ](\d{1,2})[-:/ ](\d{1,2})")
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")


def _norm(value: object) -> str:
    """Best-effort ISO date (YYYY-MM-DD) from a value, else a bare year, else ""."""
    s = str(value or "").strip()
    m = DATE_RE.search(s)
    if m:
        y, mo, d = int(m.group(1)), min(max(int(m.group(2)), 1), 12), min(max(int(m.group(3)), 1), 31)
        try:
            return datetime(y, mo, d).strftime("%Y-%m-%d")
        except ValueError:
            return f"{y:04d}"
    y = YEAR_RE.search(s)
    return y.group(0) if y else ""


def _humanize(key: str) -> str:
    return re.sub(r"[_\s]+", " ", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key)).strip().lower()


def build(db: Session, subject: Entity, depth: int = 3) -> list[dict]:
    """Dated facts about `subject`, newest first (see schemas.ChronoEvent)."""
    d = dossier.build(db, subject, depth=depth)
    ents = {subject.id: {"id": subject.id, "type": subject.type, "value": subject.value, "attrs": subject.attrs or {}}}
    for sec in d["sections"]:
        for it in sec["items"]:
            e = it["entity"]
            ents[e["id"]] = {"id": e["id"], "type": e["type"], "value": e["value"], "attrs": e.get("attrs") or {}}

    events: list[dict] = []
    for e in ents.values():
        for k, v in (e["attrs"] or {}).items():
            if any(w in k.lower() for w in DATE_KEYS):
                ts = _norm(v)
                if ts:
                    events.append({"ts": ts, "label": f"{_humanize(k)}: {v}", "kind": "attr",
                                   "entity": e["value"], "detail": e["type"]})
    ids = list(ents)
    for ev in db.scalars(select(Evidence).where(Evidence.case_id == subject.case_id, Evidence.entity_id.in_(ids))):
        m = ev.meta or {}
        ts = _norm(m.get("captured_at")) or _norm(as_utc(ev.created_at))
        kind = "capture" if m.get("url") else "evidence"
        label = (f"captured {m.get('final_url') or m.get('url')}" if m.get("url") else f"evidence: {ev.filename}")
        if ts:
            events.append({"ts": ts, "label": label, "kind": kind, "entity": ents.get(ev.entity_id, {}).get("value", ""), "detail": ""})
    for n in db.scalars(select(Note).where(Note.case_id == subject.case_id, Note.entity_id.in_(ids))):
        ts = _norm(as_utc(n.created_at))
        if ts:
            events.append({"ts": ts, "label": f"note: {n.body[:120]}", "kind": "note",
                           "entity": ents.get(n.entity_id, {}).get("value", ""), "detail": ""})
    events.sort(key=lambda x: x["ts"], reverse=True)
    return events
