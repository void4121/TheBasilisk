"""Subject dossier (ADR 0018): everything linked to one subject entity, grouped by kind, with the link that
connects each item and how sure the analyst is of it.

Walks the case graph from the subject (edge direction ignored) up to `depth` links away. Links rated
`ruled_out` are not followed and their items are left out (counted in `ruled_out`). Other subjects are listed but
not walked through: they have their own dossier. When several links reach an item at the same distance, the best
rated one is shown.
"""
from collections import Counter, defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Edge, Entity, Evidence, Note

RANK = {"confirmed": 4, "likely": 3, "possible": 2, "": 1, "ruled_out": 0}
MAX_ITEMS = 3000
SECTIONS: list[tuple[str, str, set[str]]] = [
    ("names", "Names, usernames & aliases", {"username", "alias"}),
    ("contact", "Email & phone", {"email", "phone"}),
    ("online", "Online accounts & pages", {"account", "url", "certificate", "photo"}),
    ("people", "People (associates, relatives, aliases)", {"person"}),
    ("orgs", "Organizations & employers", {"company"}),
    ("places", "Places & addresses", {"location", "address"}),
    ("breaches", "Breaches & leaks", {"breach", "threat_actor"}),
    ("infra", "Domains & infrastructure", {"domain", "host", "ip", "netblock", "asn", "port", "bucket"}),
]


def section_of(entity_type: str) -> str:
    return next((key for key, _, types in SECTIONS if entity_type in types), "other")


def build(db: Session, subject: Entity, depth: int = 2, include_ruled_out: bool = False) -> dict:
    """The dossier of `subject` as plain dicts (see schemas.DossierOut)."""
    from .routes.cases import _ent, edge_out  # one serializer for entities/edges

    case_id = subject.case_id
    ents = {e.id: e for e in db.scalars(select(Entity).where(Entity.case_id == case_id))}
    adj: dict[int, list[Edge]] = defaultdict(list)
    for e in db.scalars(select(Edge).where(Edge.case_id == case_id)):
        adj[e.source_id].append(e)
        adj[e.target_id].append(e)

    found: dict[int, tuple[int, Edge, list[str]]] = {}   # entity id -> (hops, via edge, path of values)
    ruled_out: set[int] = set()
    frontier, seen = [subject.id], {subject.id}
    for hops in range(1, max(1, min(depth, 4)) + 1):
        best: dict[int, tuple[Edge, int]] = {}
        for nid in frontier:
            for e in adj[nid]:
                other = e.target_id if e.source_id == nid else e.source_id
                if other in seen or other not in ents:
                    continue
                if e.confidence == "ruled_out" and not include_ruled_out:
                    ruled_out.add(other)
                    continue
                if other not in best or RANK.get(e.confidence, 1) > RANK.get(best[other][0].confidence, 1):
                    best[other] = (e, nid)
        frontier = []
        for other, (e, parent) in best.items():
            ruled_out.discard(other)
            seen.add(other)
            path = (found[parent][2] if parent in found else [subject.value]) + [ents[other].value]
            found[other] = (hops, e, path)
            if not ents[other].subject:
                frontier.append(other)
        if len(found) >= MAX_ITEMS or not frontier:
            break

    ids = list(found)[:MAX_ITEMS]
    notes = Counter(dict(db.execute(select(Note.entity_id, func.count()).where(Note.case_id == case_id, Note.entity_id.in_(ids))
                                    .group_by(Note.entity_id)).all()))
    files = Counter(dict(db.execute(select(Evidence.entity_id, func.count()).where(Evidence.case_id == case_id, Evidence.entity_id.in_(ids))
                                    .group_by(Evidence.entity_id)).all()))
    grouped: dict[str, list[dict]] = defaultdict(list)
    for i in ids:
        hops, e, path = found[i]
        grouped[section_of(ents[i].type)].append({"entity": _ent(ents[i]), "hops": hops, "via": edge_out(e), "path": path,
                                                  "notes": notes.get(i, 0), "evidence": files.get(i, 0)})
    titles = [(k, t) for k, t, _ in SECTIONS] + [("other", "Other")]
    sections = []
    for key, title in titles:
        items = sorted(grouped.get(key, []), key=lambda x: (-RANK.get(x["via"]["confidence"], 1), x["hops"], x["entity"]["value"].lower()))
        if items:
            sections.append({"key": key, "title": title, "items": items})
    return {"subject": _ent(subject), "sections": sections, "ruled_out": len(ruled_out - set(found))}
