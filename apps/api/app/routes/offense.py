"""Attack-surface summary and exploitation records (ADR 0019).

Exploitation here is RECORD & PLAN ONLY: the app never launches an exploit. Analysts run the tool themselves and
record the attempt and its outcome, so the engagement has a chain of custody for the report. Finding candidate
exploits (searchsploit) is the vuln_tools plugin's job (a read-only action on the local ExploitDB copy).
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import activity, attack_surface, case_files
from ..db import get_session
from ..models import Case, Entity, Exploit, as_utc, now
from ..schemas import AttackSurfaceOut, ExploitIn, ExploitOut, ExploitPatch

router = APIRouter(prefix="/api/v1/cases", tags=["offense"])


def _case(db: Session, case_id: int) -> Case:
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(404, "case not found")
    return case


def _out(x: Exploit) -> dict:
    return {"id": x.id, "case_id": x.case_id, "entity_id": x.entity_id, "title": x.title, "target": x.target,
            "status": x.status, "tool": x.tool, "technique": x.technique, "candidates": x.candidates or [],
            "outcome": x.outcome, "operator": x.operator,
            "created_at": as_utc(x.created_at).isoformat(), "updated_at": as_utc(x.updated_at).isoformat()}


def _check_entity(db: Session, case_id: int, entity_id: int | None) -> None:
    if entity_id is not None:
        e = db.get(Entity, entity_id)
        if not e or e.case_id != case_id:
            raise HTTPException(404, "entity not found in this case")


@router.get("/{case_id}/attack-surface", response_model=AttackSurfaceOut)
def get_attack_surface(case_id: int, db: Session = Depends(get_session)):
    """Per-domain external attack surface and the case's findings worst-first (ADR 0019)."""
    _case(db, case_id)
    return attack_surface.build(db, case_id)


@router.get("/{case_id}/exploits", response_model=list[ExploitOut])
def list_exploits(case_id: int, db: Session = Depends(get_session)):
    _case(db, case_id)
    rows = db.scalars(select(Exploit).where(Exploit.case_id == case_id).order_by(Exploit.id.desc())).all()
    return [_out(x) for x in rows]


@router.post("/{case_id}/exploits", response_model=ExploitOut)
def create_exploit(case_id: int, body: ExploitIn, request: Request, db: Session = Depends(get_session)):
    _case(db, case_id)
    _check_entity(db, case_id, body.entity_id)
    who = activity.actor(request)
    x = Exploit(case_id=case_id, operator=who, **body.model_dump())
    db.add(x)
    activity.log(db, case_id, "exploit.add", f"{body.title} [{body.status}]"
                 + (f" via {body.tool}" if body.tool else ""), who)
    db.commit()
    case_files.touch(case_id)
    return _out(x)


@router.patch("/{case_id}/exploits/{exploit_id}", response_model=ExploitOut)
def update_exploit(case_id: int, exploit_id: int, body: ExploitPatch, request: Request, db: Session = Depends(get_session)):
    x = db.get(Exploit, exploit_id)
    if not x or x.case_id != case_id:
        raise HTTPException(404, "exploit record not found")
    data = body.model_dump(exclude_unset=True)
    data.pop("clear_entity", None)
    if body.clear_entity:
        x.entity_id = None
    elif "entity_id" in data:
        _check_entity(db, case_id, body.entity_id)
    for k, v in data.items():
        setattr(x, k, v)
    x.updated_at = now()
    activity.log(db, case_id, "exploit.update", f"{x.title} -> {x.status}", activity.actor(request))
    db.commit()
    case_files.touch(case_id)
    return _out(x)


@router.delete("/{case_id}/exploits/{exploit_id}")
def delete_exploit(case_id: int, exploit_id: int, request: Request, db: Session = Depends(get_session)):
    x = db.get(Exploit, exploit_id)
    if not x or x.case_id != case_id:
        raise HTTPException(404, "exploit record not found")
    activity.log(db, case_id, "exploit.delete", x.title, activity.actor(request))
    db.delete(x)
    db.commit()
    case_files.touch(case_id)
    return {"deleted": exploit_id}
