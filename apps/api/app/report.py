"""Case timeline and reports (Markdown / self-contained HTML for printing to PDF). ADR 0009."""
import html
from collections import Counter, defaultdict
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Case, Edge, Entity, Evidence, Job, Note, as_utc

TIMELINE_LIMIT = 1000


def _ts(dt: datetime | None) -> str:
    return as_utc(dt).isoformat() if dt else ""


def timeline(db: Session, case_id: int) -> list[dict]:
    """Everything that happened in a case, newest first: entities added, jobs, notes, evidence."""
    values = {e.id: f"{e.type} {e.value}" for e in db.scalars(select(Entity).where(Entity.case_id == case_id))}
    events: list[dict] = []
    for e in db.scalars(select(Entity).where(Entity.case_id == case_id)):
        events.append({"ts": _ts(e.created_at), "kind": "entity", "text": f"{e.type} {e.value}", "source": e.source})
    for j in db.scalars(select(Job).where(Job.case_id == case_id)):
        text = f"{j.target} {j.status}" + (f": {j.error}" if j.error else "")
        if j.result:
            text += f" ({j.result.get('entities_emitted', 0)} entities, {j.result.get('edges_emitted', 0)} edges)"
        events.append({"ts": _ts(j.finished_at or j.created_at), "kind": "job", "text": text, "job_id": j.id})
    for n in db.scalars(select(Note).where(Note.case_id == case_id)):
        about = f" [{values.get(n.entity_id, 'deleted entity')}]" if n.entity_id else ""
        events.append({"ts": _ts(n.created_at), "kind": "note", "text": n.body[:300] + about})
    for ev in db.scalars(select(Evidence).where(Evidence.case_id == case_id)):
        events.append({"ts": _ts(ev.created_at), "kind": "evidence", "text": f"{ev.filename} ({ev.size} bytes)"})
    events.sort(key=lambda x: x["ts"], reverse=True)
    return events[:TIMELINE_LIMIT]


def report_data(db: Session, case: Case) -> dict:
    ents = db.scalars(select(Entity).where(Entity.case_id == case.id).order_by(Entity.type, Entity.value)).all()
    by_id = {e.id: e for e in ents}
    edges = db.scalars(select(Edge).where(Edge.case_id == case.id)).all()
    grouped: dict[str, list[Entity]] = defaultdict(list)
    for e in ents:
        grouped[e.type].append(e)
    notes = db.scalars(select(Note).where(Note.case_id == case.id).order_by(Note.id)).all()
    evidence = db.scalars(select(Evidence).where(Evidence.case_id == case.id).order_by(Evidence.id)).all()
    jobs = db.scalars(select(Job).where(Job.case_id == case.id).order_by(Job.id)).all()
    return {
        "case": case, "counts": Counter(e.type for e in ents), "grouped": dict(grouped),
        "edges": [(by_id[e.source_id], e.type, by_id[e.target_id]) for e in edges
                  if e.source_id in by_id and e.target_id in by_id],
        "notes": [(n, by_id.get(n.entity_id) if n.entity_id else None) for n in notes],
        "evidence": [(ev, by_id.get(ev.entity_id) if ev.entity_id else None) for ev in evidence],
        "jobs": jobs, "generated": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z"),
    }


def _attrs(e: Entity) -> str:
    return ", ".join(f"{k}: {v}" for k, v in (e.attrs or {}).items() if v not in ("", None))


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def render_markdown(d: dict) -> str:
    c = d["case"]
    out = [f"# Case report: {c.name}", "", f"Generated {d['generated']}", ""]
    if c.description:
        out += [c.description, ""]
    out += ["## Scope", "", "```", c.scope or "(no scope: unrestricted)", "```", "", "## Summary", ""]
    out += [f"- {t}: {n}" for t, n in sorted(d["counts"].items())] or ["- no entities"]
    out += ["", "## Entities", ""]
    for t, items in sorted(d["grouped"].items()):
        out += [f"### {t} ({len(items)})", "", "| value | details | source |", "|---|---|---|"]
        out += [f"| {_md(e.value)} | {_md(_attrs(e))} | {_md(e.source)} |" for e in items]
        out.append("")
    out += ["## Relationships", ""]
    out += [f"- {_md(a.value)} --{b}--> {_md(z.value)}" for a, b, z in d["edges"]] or ["- none"]
    out += ["", "## Notes", ""]
    for n, e in d["notes"]:
        out += [f"**{_ts(n.created_at)[:16]}**" + (f" about `{e.value}`" if e else ""), "", n.body, ""]
    if not d["notes"]:
        out += ["(none)", ""]
    out += ["## Evidence", "", "| file | sha256 | about | description |", "|---|---|---|---|"]
    out += [f"| {_md(ev.filename)} | `{ev.sha256}` | {_md(e.value if e else '')} | {_md(ev.description)} |"
            for ev, e in d["evidence"]]
    out += ["", "## Activity", "", "| job | transform | status | started | result |", "|---|---|---|---|---|"]
    out += [f"| {j.id} | {_md(j.target)} | {j.status} | {_ts(j.started_at)[:16]} | {_md(j.result or j.error)} |"
            for j in d["jobs"]]
    return "\n".join(out) + "\n"


CSS = """body{font:14px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;color:#111;padding:0 1rem}
h1{border-bottom:2px solid #333}h2{margin-top:2rem;border-bottom:1px solid #ccc}table{border-collapse:collapse;width:100%;margin:.5rem 0}
td,th{border:1px solid #ccc;padding:.25rem .5rem;text-align:left;vertical-align:top;font-size:13px}th{background:#f2f2f2}
code,pre{font-family:ui-monospace,monospace;font-size:12px}pre{background:#f6f6f6;padding:.5rem;white-space:pre-wrap}
.note{border-left:3px solid #888;padding-left:.75rem;margin:.75rem 0;white-space:pre-wrap}.muted{color:#666}
@media print{body{margin:0;max-width:none}h2{page-break-after:avoid}tr{page-break-inside:avoid}}"""


def render_html(d: dict) -> str:
    """Self-contained HTML; every value is escaped. Print it from the browser to get a PDF."""
    e_ = html.escape
    c = d["case"]

    def table(head: list[str], rows: list[list[str]]) -> str:
        th = "".join(f"<th>{e_(h)}</th>" for h in head)
        body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in r) + "</tr>" for r in rows)
        return f"<table><tr>{th}</tr>{body}</table>" if rows else "<p class=muted>none</p>"

    parts = [f"<!doctype html><html><head><meta charset=utf-8><title>Case report: {e_(c.name)}</title>"
             f"<style>{CSS}</style></head><body>",
             f"<h1>Case report: {e_(c.name)}</h1><p class=muted>Generated {e_(d['generated'])}</p>",
             f"<p>{e_(c.description)}</p>" if c.description else "",
             f"<h2>Scope</h2><pre>{e_(c.scope or '(no scope: unrestricted)')}</pre>",
             "<h2>Summary</h2>" + table(["type", "count"], [[e_(t), str(n)] for t, n in sorted(d["counts"].items())]),
             "<h2>Entities</h2>"]
    for t, items in sorted(d["grouped"].items()):
        parts.append(f"<h3>{e_(t)} ({len(items)})</h3>" +
                     table(["value", "details", "source"], [[f"<code>{e_(e.value)}</code>", e_(_attrs(e)), e_(e.source)] for e in items]))
    parts.append("<h2>Relationships</h2>" + table(["from", "relation", "to"],
                 [[e_(a.value), e_(b), e_(z.value)] for a, b, z in d["edges"]]))
    parts.append("<h2>Notes</h2>" + ("".join(
        f"<div class=note><span class=muted>{e_(_ts(n.created_at)[:16])}{' about ' + e_(e.value) if e else ''}</span>"
        f"<br>{e_(n.body)}</div>" for n, e in d["notes"]) or "<p class=muted>none</p>"))
    parts.append("<h2>Evidence</h2>" + table(["file", "sha256", "about", "description"],
                 [[e_(ev.filename), f"<code>{ev.sha256}</code>", e_(e.value if e else ""), e_(ev.description)]
                  for ev, e in d["evidence"]]))
    parts.append("<h2>Activity</h2>" + table(["job", "transform", "status", "started", "result"],
                 [[str(j.id), e_(j.target), e_(j.status), e_(_ts(j.started_at)[:16]), e_(str(j.result or j.error))]
                  for j in d["jobs"]]))
    parts.append("</body></html>")
    return "".join(parts)
