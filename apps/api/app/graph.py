"""Entity/edge persistence helpers (dedupe + provenance)."""
import ipaddress

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Edge, Entity
from .sdk import EdgeOut, EntityOut

LOWERCASE_TYPES = {"domain", "host", "email", "url"}


def normalize(type_: str, value: str) -> str:
    value = value.strip()
    return value.lower() if type_ in LOWERCASE_TYPES else value


def upsert_entity(db: Session, case_id: int, type_: str, value: str, label: str | None = None,
                  attrs: dict | None = None, source: str = "manual") -> Entity:
    value = normalize(type_, value)
    ent = db.scalar(select(Entity).where(Entity.case_id == case_id, Entity.type == type_, Entity.value == value))
    if ent is None:
        ent = Entity(case_id=case_id, type=type_, value=value, label=label or value,
                     attrs=attrs or {}, source=source)
        db.add(ent)
        db.flush()
    elif attrs:
        ent.attrs = {**ent.attrs, **attrs}
    return ent


def upsert_edge(db: Session, case_id: int, source_id: int, target_id: int, type_: str, source: str) -> Edge:
    edge = db.scalar(select(Edge).where(Edge.case_id == case_id, Edge.source_id == source_id,
                                        Edge.target_id == target_id, Edge.type == type_))
    if edge is None:
        edge = Edge(case_id=case_id, source_id=source_id, target_id=target_id, type=type_, source=source)
        db.add(edge)
        db.flush()
    return edge


def in_scope(scope_text: str, type_: str, value: str) -> bool:
    """Empty scope = unrestricted. Only domain/host/ip entities are checked."""
    entries = [s.strip().lower() for s in scope_text.splitlines() if s.strip()]
    if not entries or type_ not in {"domain", "host", "ip"}:
        return True
    value = value.lower()
    for e in entries:
        if "/" in e:
            try:
                if ipaddress.ip_address(value) in ipaddress.ip_network(e, strict=False):
                    return True
            except ValueError:
                pass
        elif value == e or value.endswith("." + e):
            return True
    return False


def apply_results(db: Session, case_id: int, results: list, source: str) -> dict:
    """Upsert transform output (EntityOut/EdgeOut; anything else is ignored). Caller commits."""
    made_e = made_edges = 0
    for r in results:
        if isinstance(r, EntityOut):
            upsert_entity(db, case_id, r.type, r.value, r.label, r.attrs, source)
            made_e += 1
        elif isinstance(r, EdgeOut):
            a = upsert_entity(db, case_id, r.source_type, r.source_value, source=source)
            b = upsert_entity(db, case_id, r.target_type, r.target_value, source=source)
            upsert_edge(db, case_id, a.id, b.id, r.type, source)
            made_edges += 1
    return {"entities_emitted": made_e, "edges_emitted": made_edges}
