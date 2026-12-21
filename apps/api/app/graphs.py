"""Several graphs per case (ADR 0016): membership, the main graph, and "break out".

Entities and edges belong to the case. A CaseGraph shows a subset of the entities (graph_members); an edge is
shown when both its ends are. The main graph (lowest id) also shows every entity that is in no graph, so
nothing written by a plugin that knows nothing about graphs can disappear.
"""
from collections import deque

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import CaseGraph, Edge, Entity, GraphMember

MAIN_NAME = "Main"


def main_graph(db: Session, case_id: int) -> CaseGraph:
    """The case's main graph, created on first use. Caller commits."""
    g = db.scalar(select(CaseGraph).where(CaseGraph.case_id == case_id).order_by(CaseGraph.id).limit(1))
    if g is None:
        g = CaseGraph(case_id=case_id, name=MAIN_NAME)
        db.add(g)
        db.flush()
    return g


def resolve(db: Session, case_id: int, graph_id: int | None) -> CaseGraph | None:
    """The graph `graph_id` if it belongs to the case; the main graph for None; None for a foreign/unknown id."""
    if graph_id is None:
        return main_graph(db, case_id)
    g = db.get(CaseGraph, graph_id)
    return g if g is not None and g.case_id == case_id else None


def add_members(db: Session, graph_id: int, entity_ids: set[int]) -> None:
    """Show these entities in the graph (already shown ones are skipped). Caller commits."""
    have = set(db.scalars(select(GraphMember.entity_id).where(GraphMember.graph_id == graph_id,
                                                              GraphMember.entity_id.in_(entity_ids))))
    db.add_all(GraphMember(graph_id=graph_id, entity_id=i) for i in entity_ids - have)
    db.flush()


def remove_members(db: Session, graph_id: int, entity_ids: set[int]) -> None:
    db.execute(delete(GraphMember).where(GraphMember.graph_id == graph_id, GraphMember.entity_id.in_(entity_ids)))


def members(db: Session, case_id: int) -> dict[int, list[int]]:
    """graph id -> entity ids shown in it, for every graph of the case (main includes the ungrouped)."""
    main = main_graph(db, case_id)
    out: dict[int, list[int]] = {g.id: [] for g in db.scalars(select(CaseGraph).where(CaseGraph.case_id == case_id))}
    grouped: set[int] = set()
    for gid, eid in db.execute(select(GraphMember.graph_id, GraphMember.entity_id)
                               .join(CaseGraph, CaseGraph.id == GraphMember.graph_id).where(CaseGraph.case_id == case_id)):
        out[gid].append(eid)
        grouped.add(eid)
    out[main.id] += [i for i in db.scalars(select(Entity.id).where(Entity.case_id == case_id)) if i not in grouped]
    return out


def _children(db: Session, case_id: int, shown: set[int]) -> tuple[dict[int, set[int]], dict[int, set[int]]]:
    """Outgoing and incoming neighbours, using only edges whose both ends are in `shown`."""
    out: dict[int, set[int]] = {}
    inc: dict[int, set[int]] = {}
    for a, b in db.execute(select(Edge.source_id, Edge.target_id).where(Edge.case_id == case_id)):
        if a in shown and b in shown:
            out.setdefault(a, set()).add(b)
            inc.setdefault(b, set()).add(a)
    return out, inc


def branch(db: Session, case_id: int, shown: set[int], roots: set[int]) -> tuple[set[int], set[int]]:
    """What a break out of `roots` takes from a graph showing `shown`.

    Returns (copy, move): `copy` = the roots and everything reachable from them along edge direction;
    `move` = the part of it that hangs ONLY off this branch (no incoming link from anything else in the graph),
    which can leave the source graph without breaking its other links. Roots are never in `move`.
    """
    out, inc = _children(db, case_id, shown)
    copy, queue = set(roots), deque(roots)
    while queue:
        for nxt in out.get(queue.popleft(), ()):
            if nxt not in copy:
                copy.add(nxt)
                queue.append(nxt)
    move = copy - roots
    changed = True
    while changed:  # drop nodes fed from outside the branch, then whatever only they fed, until stable
        changed = False
        for n in list(move):
            if any(p not in move and p not in roots for p in inc.get(n, ())):
                move.discard(n)
                changed = True
    return copy, move


def break_out(db: Session, case_id: int, source: CaseGraph, roots: set[int], name: str, move: bool) -> tuple[CaseGraph, int]:
    """Make a new graph from `roots` + their branch in `source`; optionally take the branch out of `source`.

    Returns (new graph, number of entities removed from the source). Caller commits.
    """
    shown = set(members(db, case_id)[source.id])
    copy, movable = branch(db, case_id, shown, roots & shown)
    new = CaseGraph(case_id=case_id, name=name)
    db.add(new)
    db.flush()
    add_members(db, new.id, copy)
    moved = 0
    if move and movable:
        if source.id == main_graph(db, case_id).id:
            add_members(db, source.id, shown - movable)  # ungrouped entities must become explicit members first
        remove_members(db, source.id, movable)
        moved = len(movable)
    return new, moved


def delete_graph(db: Session, case_id: int, g: CaseGraph) -> None:
    """Remove a (non-main) graph; its entities that are in no other graph go back to the main graph."""
    ids = set(db.scalars(select(GraphMember.entity_id).where(GraphMember.graph_id == g.id)))
    elsewhere = set(db.scalars(select(GraphMember.entity_id).where(GraphMember.graph_id != g.id,
                                                                   GraphMember.entity_id.in_(ids))))
    main = main_graph(db, case_id)
    db.delete(g)
    db.flush()
    add_members(db, main.id, ids - elsewhere)
