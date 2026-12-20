from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import graph
from ..db import get_session
from ..models import Case, Edge, Entity
from ..plugins import find_transform, run_transform
from ..schemas import CaseIn, CaseOut, EntityIn, RunIn
from ..sdk import EdgeOut, EntityOut, InputEntity

router = APIRouter(prefix="/api/v1/cases", tags=["cases"])


def _case(db: Session, case_id: int) -> Case:
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(404, "case not found")
    return case


def _ent(e: Entity) -> dict:
    return {"id": e.id, "type": e.type, "value": e.value, "label": e.label, "attrs": e.attrs, "source": e.source}


@router.get("", response_model=list[CaseOut])
def list_cases(db: Session = Depends(get_session)):
    return db.scalars(select(Case).order_by(Case.id.desc())).all()


@router.post("", response_model=CaseOut)
def create_case(body: CaseIn, db: Session = Depends(get_session)):
    case = Case(**body.model_dump())
    db.add(case)
    db.commit()
    return case


@router.put("/{case_id}", response_model=CaseOut)
def update_case(case_id: int, body: CaseIn, db: Session = Depends(get_session)):
    case = _case(db, case_id)
    for k, v in body.model_dump().items():
        setattr(case, k, v)
    db.commit()
    return case


@router.get("/{case_id}/graph")
def get_graph(case_id: int, db: Session = Depends(get_session)):
    _case(db, case_id)
    ents = db.scalars(select(Entity).where(Entity.case_id == case_id)).all()
    edges = db.scalars(select(Edge).where(Edge.case_id == case_id)).all()
    return {"nodes": [_ent(e) for e in ents],
            "edges": [{"id": e.id, "source": e.source_id, "target": e.target_id, "type": e.type} for e in edges]}


@router.post("/{case_id}/entities")
def add_entity(case_id: int, body: EntityIn, db: Session = Depends(get_session)):
    _case(db, case_id)
    ent = graph.upsert_entity(db, case_id, body.type, body.value)
    db.commit()
    return _ent(ent)


@router.delete("/{case_id}/entities/{entity_id}")
def delete_entity(case_id: int, entity_id: int, db: Session = Depends(get_session)):
    ent = db.get(Entity, entity_id)
    if not ent or ent.case_id != case_id:
        raise HTTPException(404, "entity not found")
    db.query(Edge).filter((Edge.source_id == entity_id) | (Edge.target_id == entity_id)).delete()
    db.delete(ent)
    db.commit()
    return {"deleted": entity_id}


@router.post("/{case_id}/transforms/run")
async def run(case_id: int, body: RunIn, db: Session = Depends(get_session)):
    case = _case(db, case_id)
    found = find_transform(body.transform)
    if not found:
        raise HTTPException(404, "unknown transform")
    meta, fn = found
    ents = [e for e in (db.get(Entity, i) for i in body.entity_ids) if e and e.case_id == case_id]
    ents = [e for e in ents if e.type in meta.input_types]
    if not ents:
        raise HTTPException(400, f"no selected entities of type {meta.input_types}")
    if not meta.passive:
        bad = [e.value for e in ents if not graph.in_scope(case.scope, e.type, e.value)]
        if bad:
            raise HTTPException(403, f"out of scope for active transform: {', '.join(bad)}")
    try:
        results = await run_transform(fn, [InputEntity(e.type, e.value, e.attrs) for e in ents], body.options)
    except TimeoutError:
        raise HTTPException(504, "transform timed out")
    except Exception as exc:  # plugin errors must not crash the API
        raise HTTPException(502, f"transform failed: {exc}")
    src = f"transform:{body.transform}"
    made_e = made_edges = 0
    for r in results:
        if isinstance(r, EntityOut):
            graph.upsert_entity(db, case_id, r.type, r.value, r.label, r.attrs, src)
            made_e += 1
        elif isinstance(r, EdgeOut):
            a = graph.upsert_entity(db, case_id, r.source_type, r.source_value, source=src)
            b = graph.upsert_entity(db, case_id, r.target_type, r.target_value, source=src)
            graph.upsert_edge(db, case_id, a.id, b.id, r.type, src)
            made_edges += 1
    db.commit()
    return {"entities_emitted": made_e, "edges_emitted": made_edges}
