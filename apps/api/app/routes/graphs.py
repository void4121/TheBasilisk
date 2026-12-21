"""Graphs (tabs) of a case: list, create, rename, delete, break out, remove entities from one. ADR 0016."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import case_files, graphs
from ..db import get_session
from ..models import CaseGraph, Entity
from ..schemas import BreakOutIn, BreakOutOut, CaseGraphIn, CaseGraphOut, EntityIdsIn
from .cases import _case

router = APIRouter(prefix="/api/v1/cases/{case_id}/graphs", tags=["graphs"])


def _list(db: Session, case_id: int) -> list[CaseGraphOut]:
    shown = graphs.members(db, case_id)
    main = graphs.main_graph(db, case_id).id
    db.commit()
    rows = db.scalars(select(CaseGraph).where(CaseGraph.case_id == case_id).order_by(CaseGraph.id))
    return [CaseGraphOut(id=g.id, name=g.name, main=g.id == main, entity_ids=sorted(shown.get(g.id, []))) for g in rows]


def _one(db: Session, case_id: int, graph_id: int) -> CaseGraph:
    g = db.get(CaseGraph, graph_id)
    if not g or g.case_id != case_id:
        raise HTTPException(404, "graph not found")
    return g


@router.get("", response_model=list[CaseGraphOut])
def list_graphs(case_id: int, db: Session = Depends(get_session)):
    """Every graph of the case, main first, with the ids of the entities each one shows."""
    _case(db, case_id)
    return _list(db, case_id)


@router.post("", response_model=CaseGraphOut)
def create_graph(case_id: int, body: CaseGraphIn, db: Session = Depends(get_session)):
    """An empty graph: add entities to it from the palette or by running transforms in it."""
    _case(db, case_id)
    graphs.main_graph(db, case_id)  # the first graph made must not become the main one
    g = CaseGraph(case_id=case_id, name=body.name.strip())
    db.add(g)
    db.commit()
    return CaseGraphOut(id=g.id, name=g.name, main=False, entity_ids=[])


@router.patch("/{graph_id}", response_model=CaseGraphOut)
def rename_graph(case_id: int, graph_id: int, body: CaseGraphIn, db: Session = Depends(get_session)):
    g = _one(db, case_id, graph_id)
    g.name = body.name.strip()
    db.commit()
    case_files.touch(case_id)
    return next(x for x in _list(db, case_id) if x.id == graph_id)


@router.delete("/{graph_id}")
def delete_graph(case_id: int, graph_id: int, db: Session = Depends(get_session)):
    """Delete a graph, not its entities: those in no other graph go back to the main graph."""
    g = _one(db, case_id, graph_id)
    if g.id == graphs.main_graph(db, case_id).id:
        raise HTTPException(400, "the main graph cannot be deleted")
    graphs.delete_graph(db, case_id, g)
    db.commit()
    case_files.touch(case_id)
    return {"deleted": graph_id}


@router.post("/{graph_id}/breakout", response_model=BreakOutOut)
def break_out(case_id: int, graph_id: int, body: BreakOutIn, db: Session = Depends(get_session)):
    """New graph with the given entities and everything reachable from them (following link direction).
    With move=true the part that hangs only off them leaves the source graph; shared nodes stay in both."""
    src = _one(db, case_id, graph_id)
    roots = set(db.scalars(select(Entity.id).where(Entity.case_id == case_id, Entity.id.in_(set(body.entity_ids)))))
    if not roots & set(graphs.members(db, case_id)[src.id]):
        raise HTTPException(400, "none of these entities are in this graph")
    new, moved = graphs.break_out(db, case_id, src, roots, body.name.strip(), body.move)
    db.commit()
    case_files.touch(case_id)
    return BreakOutOut(graph=next(x for x in _list(db, case_id) if x.id == new.id), moved=moved)


@router.post("/{graph_id}/remove")
def remove_from_graph(case_id: int, graph_id: int, body: EntityIdsIn, db: Session = Depends(get_session)):
    """Stop showing entities in this graph (they stay in the case). Not for the main graph: there an entity
    in no other graph would still be shown, so use delete instead."""
    g = _one(db, case_id, graph_id)
    if g.id == graphs.main_graph(db, case_id).id:
        raise HTTPException(400, "use delete on the main graph")
    graphs.remove_members(db, g.id, set(body.ids))
    db.commit()
    case_files.touch(case_id)
    return {"removed": body.ids}
