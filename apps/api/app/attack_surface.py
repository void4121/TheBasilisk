"""Attack-surface summary per domain, and case-wide finding prioritisation (ADR 0019).

Walks the case graph from each `domain` entity (edge direction ignored) and gathers the hosts, IPs, open
services, URLs, software and vulnerabilities reachable from it. Other domains / companies are boundaries: the
walk does not pass through them, so each domain's surface stays its own. Vulnerabilities are ranked by a simple
priority score built from CISA KEV membership, EPSS probability and the scanner's severity, so the findings that
matter most sort to the top. Pure (no I/O beyond the DB read); unit-tested.
"""
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Edge, Entity

CRIT_RANK = {"": 0, "info": 1, "low": 2, "medium": 3, "high": 4, "critical": 5}
SEV_SCORE = {"critical": 60, "high": 45, "medium": 25, "low": 10, "info": 0, "unknown": 15, "": 15}
BOUNDARY = {"domain", "company", "person"}          # do not walk through these: they anchor their own surface
INFRA = {"host", "ip", "netblock", "port", "url", "software", "certificate", "vulnerability", "bucket"}
MAX_DEPTH = 5


def _num(v: object) -> float | None:
    try:
        return float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def score_vuln(e: Entity) -> dict:
    """One vulnerability entity -> {value, label, severity, epss, kev, ransomware, priority} (ADR 0019)."""
    a = e.attrs or {}
    epss = _num(a.get("epss"))
    kev = bool(a.get("kev"))
    ransomware = bool(a.get("kev_ransomware") or a.get("ransomware"))
    sev = str(a.get("severity") or "").lower()
    if sev not in SEV_SCORE:
        sev = "high" if kev else ("critical" if (epss or 0) >= 0.5 else "")  # derive when the scanner gave none
    priority = SEV_SCORE.get(sev, 15)
    if kev:
        priority += 30
    if ransomware:
        priority += 10
    if epss is not None:
        priority += round(epss * 20)
    return {"value": e.value, "label": e.label or e.value, "severity": sev, "epss": epss,
            "kev": kev, "ransomware": ransomware, "priority": min(priority, 100)}


def _reachable(start: int, adj: dict[int, list[int]], ents: dict[int, Entity]) -> set[int]:
    seen, frontier = {start}, [start]
    for _ in range(MAX_DEPTH):
        nxt = []
        for nid in frontier:
            for other in adj[nid]:
                if other in seen or other not in ents:
                    continue
                seen.add(other)
                if ents[other].type not in BOUNDARY:   # stop at the next domain / company / person
                    nxt.append(other)
        frontier = nxt
        if not frontier:
            break
    seen.discard(start)
    return seen


def _service(e: Entity) -> str:
    svc = (e.attrs or {}).get("service") or (e.attrs or {}).get("product")
    return f"{e.value} ({svc})" if svc else e.value


def build(db: Session, case_id: int) -> dict:
    """Attack-surface summary of a case (see schemas.AttackSurfaceOut)."""
    from .routes.cases import _ent  # single entity serializer

    ents = {e.id: e for e in db.scalars(select(Entity).where(Entity.case_id == case_id))}
    adj: dict[int, list[int]] = defaultdict(list)
    for e in db.scalars(select(Edge).where(Edge.case_id == case_id)):
        adj[e.source_id].append(e.target_id)
        adj[e.target_id].append(e.source_id)

    assets, covered = [], set()
    for dom in sorted((e for e in ents.values() if e.type == "domain"), key=lambda e: e.value):
        reach = _reachable(dom.id, adj, ents)
        covered |= reach
        members = [ents[i] for i in reach]
        by_type: dict[str, list[Entity]] = defaultdict(list)
        for m in members:
            by_type[m.type].append(m)
        crit = max([dom.criticality or ""] + [m.criticality or "" for m in members], key=lambda c: CRIT_RANK.get(c, 0))
        vulns = sorted((score_vuln(m) for m in by_type.get("vulnerability", [])), key=lambda v: -v["priority"])
        assets.append({
            "domain": _ent(dom),
            "hosts": len(by_type.get("host", [])),
            "ips": len(by_type.get("ip", [])),
            "services": sorted(_service(p) for p in by_type.get("port", []))[:200],
            "urls": len(by_type.get("url", [])),
            "software": sorted({m.value for m in by_type.get("software", [])})[:200],
            "vulns": vulns,
            "criticality": crit,
        })

    priority = sorted((score_vuln(e) for e in ents.values() if e.type == "vulnerability"),
                      key=lambda v: (-v["priority"], v["value"]))[:200]
    unassigned = sum(1 for e in ents.values() if e.type in INFRA and e.id not in covered)
    counts: dict[str, int] = defaultdict(int)
    for e in ents.values():
        if e.criticality:
            counts[e.criticality] += 1
    return {"assets": assets, "priority": priority, "unassigned": unassigned, "counts": dict(counts)}
