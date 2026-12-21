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


SCOPED_TYPES = {"domain", "host", "ip", "netblock"}


def _network(text: str) -> ipaddress.IPv4Network | ipaddress.IPv6Network | None:
    try:
        return ipaddress.ip_network(text, strict=False)
    except ValueError:
        return None


def in_scope(scope_text: str, type_: str, value: str) -> bool:
    """Empty scope = unrestricted. Only domain/host/ip/netblock entities are checked.

    A netblock is in scope only if the whole block lies inside one scope IP/CIDR entry.
    """
    entries = [s.strip().lower() for s in scope_text.splitlines() if s.strip()]
    if not entries or type_ not in SCOPED_TYPES:
        return True
    value = value.strip().lower()
    if type_ == "netblock":
        block = _network(value)
        return block is not None and any(
            (net := _network(e)) is not None and block.version == net.version and block.subnet_of(net)
            for e in entries)
    for e in entries:
        if "/" in e:
            net = _network(e)
            try:
                if net is not None and ipaddress.ip_address(value) in net:
                    return True
            except ValueError:
                pass
        elif value == e or value.endswith("." + e):
            return True
    return False


def apply_results(db: Session, case_id: int, results: list, source: str, graph_id: int | None = None) -> dict:
    """Upsert transform output (EntityOut/EdgeOut; anything else is ignored) and show every entity it touches
    in graph `graph_id` (the graph the job was started from; None = the main graph). Caller commits."""
    from .graphs import add_members, resolve  # graphs imports models only; local import keeps this module light
    made_e = made_edges = 0
    touched: set[int] = set()
    for r in results:
        if isinstance(r, EntityOut):
            touched.add(upsert_entity(db, case_id, r.type, r.value, r.label, r.attrs, source).id)
            made_e += 1
        elif isinstance(r, EdgeOut):
            a = upsert_entity(db, case_id, r.source_type, r.source_value, source=source)
            b = upsert_entity(db, case_id, r.target_type, r.target_value, source=source)
            upsert_edge(db, case_id, a.id, b.id, r.type, source)
            touched |= {a.id, b.id}
            made_edges += 1
    g = resolve(db, case_id, graph_id) or resolve(db, case_id, None)  # graph deleted while the job ran: main
    if touched and g is not None:
        add_members(db, g.id, touched)
    return {"entities_emitted": made_e, "edges_emitted": made_edges}


def shortest_path(db: Session, case_id: int, source_id: int, target_id: int,
                  max_nodes: int = 50_000) -> tuple[list[int], list[int]] | None:
    """Fewest-hops path between two entities, ignoring edge direction. Returns (node ids, edge ids) or None.

    Plain BFS over the case's edges; a graph database backend could replace this function.
    """
    from collections import deque
    adj: dict[int, list[tuple[int, int]]] = {}
    for eid, a, b in db.execute(select(Edge.id, Edge.source_id, Edge.target_id).where(Edge.case_id == case_id)):
        adj.setdefault(a, []).append((b, eid))
        adj.setdefault(b, []).append((a, eid))
    prev: dict[int, tuple[int, int] | None] = {source_id: None}
    queue = deque([source_id])
    while queue and len(prev) <= max_nodes:
        node = queue.popleft()
        if node == target_id:
            nodes, edges = [node], []
            while prev[node] is not None:
                node, eid = prev[node]
                nodes.append(node)
                edges.append(eid)
            return nodes[::-1], edges[::-1]
        for nxt, eid in adj.get(node, []):
            if nxt not in prev:
                prev[nxt] = (node, eid)
                queue.append(nxt)
    return None
