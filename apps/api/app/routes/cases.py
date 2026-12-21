from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import case_files, events, graph, graphs, jobs
from ..db import get_session
from ..models import Case, Edge, Entity, Job
from ..plugins import find_transform
from ..schemas import CaseIn, CaseOut, EntityIdsIn, EntityIn, EntityPatch, GraphOut, NodeOut, PathOut, RunIn
from ..sdk import InputEntity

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
    db.flush()
    graphs.main_graph(db, case.id)
    db.commit()
    case_files.touch(case.id)
    return case


@router.put("/{case_id}", response_model=CaseOut)
def update_case(case_id: int, body: CaseIn, db: Session = Depends(get_session)):
    case = _case(db, case_id)
    for k, v in body.model_dump().items():
        setattr(case, k, v)
    db.commit()
    case_files.touch(case_id)
    return case


@router.get("/{case_id}/graph", response_model=GraphOut)
def get_graph(case_id: int, db: Session = Depends(get_session)):
    _case(db, case_id)
    ents = db.scalars(select(Entity).where(Entity.case_id == case_id)).all()
    edges = db.scalars(select(Edge).where(Edge.case_id == case_id)).all()
    return {"nodes": [_ent(e) for e in ents],
            "edges": [{"id": e.id, "source": e.source_id, "target": e.target_id, "type": e.type} for e in edges]}


@router.post("/{case_id}/entities", response_model=NodeOut)
def add_entity(case_id: int, body: EntityIn, db: Session = Depends(get_session)):
    _case(db, case_id)
    g = graphs.resolve(db, case_id, body.graph_id)
    if g is None:
        raise HTTPException(404, "graph not found in this case")
    created: set[int] = set()
    ent = graph.upsert_entity(db, case_id, body.type, body.value, created=created)
    graphs.add_members(db, g.id, {ent.id})
    db.commit()
    case_files.touch(case_id)
    if created:
        events.emit("entities_added", case_id=case_id, entity_ids=[ent.id], graph_id=g.id, depth=0, job_id=None)
    return _ent(ent)


@router.patch("/{case_id}/entities/{entity_id}", response_model=NodeOut)
def edit_entity(case_id: int, entity_id: int, body: EntityPatch, db: Session = Depends(get_session)):
    """Rename an entity: change its value and/or its display label. If the new value already exists as an entity
    of the same type in this case: 409, or with merge=true this entity is folded into that one (returned)."""
    ent = db.get(Entity, entity_id)
    if not ent or ent.case_id != case_id:
        raise HTTPException(404, "entity not found")
    if body.value is not None:
        value = graph.normalize(ent.type, body.value)
        if not value:
            raise HTTPException(400, "value must not be empty")
        if value != ent.value:
            clash = db.scalar(select(Entity).where(Entity.case_id == case_id, Entity.type == ent.type, Entity.value == value))
            if clash and not body.merge:
                raise HTTPException(409, f"this case already has a {ent.type} {value!r}")
            if clash:
                merged = graph.merge_entities(db, ent, clash)
                if body.label is not None:
                    merged.label = body.label.strip() or merged.value
                db.commit()
                case_files.touch(case_id)
                return _ent(merged)
            if ent.label in ("", ent.value) and body.label is None:
                ent.label = value  # the label just mirrored the value: keep mirroring it
            ent.value = value
    if body.label is not None:
        ent.label = body.label.strip() or ent.value
    db.commit()
    case_files.touch(case_id)
    return _ent(ent)


@router.delete("/{case_id}/entities/{entity_id}")
def delete_entity(case_id: int, entity_id: int, db: Session = Depends(get_session)):
    ent = db.get(Entity, entity_id)
    if not ent or ent.case_id != case_id:
        raise HTTPException(404, "entity not found")
    db.query(Edge).filter((Edge.source_id == entity_id) | (Edge.target_id == entity_id)).delete()
    db.delete(ent)
    db.commit()
    case_files.touch(case_id)
    return {"deleted": entity_id}


@router.post("/{case_id}/entities/delete")
def delete_entities(case_id: int, body: EntityIdsIn, db: Session = Depends(get_session)):
    """Delete many entities of one case (with their edges, notes) in one transaction. Ids from other cases or
    that no longer exist are ignored; returns the ids actually deleted."""
    _case(db, case_id)
    ents = db.scalars(select(Entity).where(Entity.case_id == case_id, Entity.id.in_(set(body.ids)))).all()
    ids = [e.id for e in ents]
    if ids:
        db.query(Edge).filter(Edge.source_id.in_(ids) | Edge.target_id.in_(ids)).delete(synchronize_session=False)
        for e in ents:
            db.delete(e)
        db.commit()
        case_files.touch(case_id)
    return {"deleted": ids}


@router.get("/{case_id}/path", response_model=PathOut)
def find_path(case_id: int, source: int, target: int, db: Session = Depends(get_session)):
    """Shortest path between two entities of the case (edge direction ignored)."""
    _case(db, case_id)
    for i in (source, target):
        e = db.get(Entity, i)
        if not e or e.case_id != case_id:
            raise HTTPException(404, "entity not found in this case")
    found = graph.shortest_path(db, case_id, source, target)
    return {"found": found is not None, "nodes": found[0] if found else [], "edges": found[1] if found else []}


def start_transform_job(db: Session, case_id: int, body: RunIn, auto: dict | None = None) -> Job:
    """Validate a transform run (incl. the scope check for active transforms) and start it as a job.

    This is the ONLY way transforms are started; both the sync run endpoint and /jobs call it.
    """
    case = _case(db, case_id)
    found = find_transform(body.transform)
    if not found:
        raise HTTPException(404, "unknown transform")
    meta, fn = found
    target_graph = graphs.resolve(db, case_id, body.graph_id)
    if target_graph is None:
        raise HTTPException(404, "graph not found in this case")
    db.commit()  # resolve() may have created the main graph
    ents = [e for e in (db.get(Entity, i) for i in body.entity_ids) if e and e.case_id == case_id]
    ents = [e for e in ents if e.type in meta.input_types]
    if not ents:
        raise HTTPException(400, f"no selected entities of type {meta.input_types}")
    if not meta.passive:
        bad = [e.value for e in ents if not graph.in_scope(case.scope, e.type, e.value)]
        if bad:
            raise HTTPException(403, f"out of scope for active transform: {', '.join(bad)}")
    inputs = [InputEntity(e.type, e.value, e.attrs) for e in ents]
    return jobs.manager.submit_transform(case_id, body.transform, fn, inputs, [e.id for e in ents], body.options,
                                        meta.timeout,
                                        target_graph.id, auto)


@router.post("/{case_id}/transforms/run", deprecated=True)
async def run(case_id: int, body: RunIn, db: Session = Depends(get_session)):
    """Run a transform and wait for it (deprecated, ADR 0017: use POST /cases/{id}/jobs + the SSE stream).
    Kept for scripts (curl) and tests; the UI no longer uses it. It is recorded as a job too."""
    job = await jobs.manager.wait(start_transform_job(db, case_id, body).id)
    if job.status == "succeeded":
        return job.result
    if job.error.startswith(jobs.TIMEOUT_PREFIX):
        raise HTTPException(504, "transform timed out")
    raise HTTPException(502, f"transform failed: {job.error}")
