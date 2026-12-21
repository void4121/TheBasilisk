"""Subjects and their dossiers (ADR 0018)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import chronology, dossier
from ..db import get_session
from ..models import Entity
from ..schemas import ChronoEvent, DossierOut, NodeOut
from .cases import _case, _ent, _entity

router = APIRouter(prefix="/api/v1/cases/{case_id}", tags=["subjects"])


@router.get("/subjects", response_model=list[NodeOut])
def list_subjects(case_id: int, db: Session = Depends(get_session)):
    """Entities marked as subjects of the case (PATCH /entities/{id} {"subject": true})."""
    _case(db, case_id)
    return [_ent(e) for e in db.scalars(select(Entity).where(Entity.case_id == case_id, Entity.subject.is_(True)).order_by(Entity.id))]


@router.get("/subjects/{entity_id}/dossier", response_model=DossierOut)
def get_dossier(case_id: int, entity_id: int, depth: int = Query(2, ge=1, le=4), include_ruled_out: bool = False,
                db: Session = Depends(get_session)):
    """Everything linked to this entity (it need not be marked as a subject), grouped by kind."""
    ent = _entity(db, case_id, entity_id)
    return dossier.build(db, ent, depth, include_ruled_out)


@router.get("/subjects/{entity_id}/timeline", response_model=list[ChronoEvent])
def get_subject_timeline(case_id: int, entity_id: int, depth: int = Query(3, ge=1, le=4),
                         db: Session = Depends(get_session)):
    """Dated facts about this subject and everything in its dossier, newest first (ADR 0020)."""
    ent = _entity(db, case_id, entity_id)
    return chronology.build(db, ent, depth)
