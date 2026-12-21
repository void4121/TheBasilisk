"""Case timeline and reports (Markdown / self-contained HTML for printing to PDF). ADR 0009."""
import html
from collections import Counter, defaultdict
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import activity, attack_surface, dossier
from .models import Case, Edge, Entity, Evidence, Exploit, Job, Note, as_utc

EXPLOIT_STATUS = {"planned": "planned", "attempted": "attempted", "succeeded": "SUCCEEDED", "failed": "failed",
                  "not_exploitable": "not exploitable"}

TIMELINE_LIMIT = 1000
INTAKE_LABELS = [("client", "Client"), ("case_ref", "Reference"), ("purpose", "Purpose"), ("legal_basis", "Legal basis"),
                 ("authorized_by", "Authorized by"), ("authorized_on", "Authorized on"), ("retention_until", "Keep data until"),
                 ("restrictions", "Restrictions")]
CONF_LABEL = {"confirmed": "confirmed", "likely": "likely", "possible": "possible", "ruled_out": "ruled out", "": "not rated"}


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


def report_data(db: Session, case: Case, confirmed_only: bool = False) -> dict:
    """Everything a report shows. confirmed_only: only links rated "confirmed", entities they touch and the
    subjects (ADR 0018). Ruled-out links are always listed apart, never as findings."""
    ents = db.scalars(select(Entity).where(Entity.case_id == case.id).order_by(Entity.type, Entity.value)).all()
    by_id = {e.id: e for e in ents}
    all_edges = db.scalars(select(Edge).where(Edge.case_id == case.id).order_by(Edge.id)).all()
    ruled_out = [e for e in all_edges if e.confidence == "ruled_out"]
    edges = [e for e in all_edges if e.confidence != "ruled_out" and (not confirmed_only or e.confidence == "confirmed")]
    if confirmed_only:
        keep = {i for e in edges for i in (e.source_id, e.target_id)} | {e.id for e in ents if e.subject}
        ents = [e for e in ents if e.id in keep]
    grouped: dict[str, list[Entity]] = defaultdict(list)
    for e in ents:
        grouped[e.type].append(e)
    notes = db.scalars(select(Note).where(Note.case_id == case.id).order_by(Note.id)).all()
    evidence = db.scalars(select(Evidence).where(Evidence.case_id == case.id).order_by(Evidence.id)).all()
    jobs = db.scalars(select(Job).where(Job.case_id == case.id).order_by(Job.id)).all()
    if confirmed_only:  # client version: no leads that were not confirmed, so no raw job/activity history either
        kept = {e.id for e in ents}
        notes = [n for n in notes if n.entity_id is None or n.entity_id in kept]
        evidence = [ev for ev in evidence if ev.entity_id in kept]
        jobs = []
    subjects = []
    for subj in (e for e in ents if e.subject):
        d = dossier.build(db, subj)
        for sec in d["sections"]:
            sec["items"] = [i for i in sec["items"] if not confirmed_only or i["via"]["confidence"] == "confirmed"]
        subjects.append({"entity": subj, "sections": [x for x in d["sections"] if x["items"]], "ruled_out": d["ruled_out"]})
    pairs = lambda rows: [(by_id[e.source_id], e, by_id[e.target_id]) for e in rows  # noqa: E731
                          if e.source_id in by_id and e.target_id in by_id]
    surface = attack_surface.build(db, case.id)
    exploits = db.scalars(select(Exploit).where(Exploit.case_id == case.id).order_by(Exploit.id)).all()
    return {
        "surface": surface, "exploits": exploits,
        "case": case, "counts": Counter(e.type for e in ents), "grouped": dict(grouped), "confirmed_only": confirmed_only,
        "intake": [(label, (case.intake or {}).get(k, "")) for k, label in INTAKE_LABELS if (case.intake or {}).get(k)],
        "subjects": subjects, "links": pairs(edges), "ruled_out": pairs(ruled_out),
        "activity": [] if confirmed_only else activity.entries(db, case.id, 2000),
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
    out = [f"# Case report: {c.name}", "", f"Generated {d['generated']}" + (" · confirmed findings only" if d["confirmed_only"] else ""), ""]
    if c.description:
        out += [c.description, ""]
    if d["intake"]:
        out += ["## Engagement", "", "| | |", "|---|---|", *(f"| {k} | {_md(v)} |" for k, v in d["intake"]), ""]
    out += ["## Scope", "", "```", c.scope or "(no scope: unrestricted)", "```", ""]
    for sj in d["subjects"]:
        e = sj["entity"]
        out += [f"## Subject: {_md(e.label or e.value)}", "", f"{e.type} `{e.value}`", ""]
        for sec in sj["sections"]:
            out += [f"### {sec['title']}", "", "| item | link | confidence | note | source |", "|---|---|---|---|---|"]
            out += [f"| {_md(i['entity']['value'])} | {_md(' → '.join(i['path']))} ({_md(i['via']['type'])}) | "
                    f"{CONF_LABEL.get(i['via']['confidence'], '')} | {_md(i['via']['note'])} | {_md(i['via']['origin'])} |" for i in sec["items"]]
            out.append("")
        if sj["ruled_out"]:
            out += [f"{sj['ruled_out']} item(s) ruled out (see Ruled out).", ""]
    sfc = d["surface"]
    if sfc["assets"]:
        out += ["## Attack surface", "", "| domain | hosts | IPs | services | URLs | software | findings | criticality |",
                "|---|---|---|---|---|---|---|---|"]
        out += [f"| {_md(a['domain']['value'])} | {a['hosts']} | {a['ips']} | {len(a['services'])} | {a['urls']} | "
                f"{len(a['software'])} | {len(a['vulns'])} | {a['criticality'] or '-'} |" for a in sfc["assets"]]
        out.append("")
    if sfc["priority"]:
        out += ["## Priority findings", "", "| finding | severity | EPSS | KEV | priority |", "|---|---|---|---|---|"]
        out += [f"| {_md(v['label'])} ({_md(v['value'])}) | {v['severity'] or '-'} | "
                f"{str(round(v['epss'] * 100, 1)) + '%' if v['epss'] is not None else '-'} | "
                f"{'yes (ransomware)' if v['ransomware'] else 'yes' if v['kev'] else '-'} | {v['priority']} |"
                for v in sfc["priority"][:50]]
        out.append("")
    if d["exploits"]:
        out += ["## Exploitation", "", "_Record and plan only; the platform does not launch exploits._", "",
                "| title | target | status | tool | technique | outcome |", "|---|---|---|---|---|---|"]
        out += [f"| {_md(x.title)} | {_md(x.target)} | {EXPLOIT_STATUS.get(x.status, x.status)} | {_md(x.tool)} | "
                f"{_md(x.technique)} | {_md(x.outcome)} |" for x in d["exploits"]]
        out.append("")
    out += ["## Summary", ""]
    out += [f"- {t}: {n}" for t, n in sorted(d["counts"].items())] or ["- no entities"]
    out += ["", "## Entities", ""]
    for t, items in sorted(d["grouped"].items()):
        out += [f"### {t} ({len(items)})", "", "| value | details | source |", "|---|---|---|"]
        out += [f"| {_md(e.value)} | {_md(_attrs(e))} | {_md(e.source)} |" for e in items]
        out.append("")
    out += ["## Relationships", "", "| from | relation | to | confidence | note |", "|---|---|---|---|---|"]
    out += [f"| {_md(a.value)} | {_md(e.type)} | {_md(z.value)} | {CONF_LABEL.get(e.confidence, '')} | {_md(e.note)} |"
            for a, e, z in d["links"]]
    if d["ruled_out"]:
        out += ["", "## Ruled out", "", "Links checked and found NOT to belong (e.g. a namesake).", ""]
        out += [f"- {_md(a.value)} --{e.type}--> {_md(z.value)}" + (f": {_md(e.note)}" if e.note else "") for a, e, z in d["ruled_out"]]
    out += ["", "## Notes", ""]
    for n, e in d["notes"]:
        out += [f"**{_ts(n.created_at)[:16]}**" + (f" about `{e.value}`" if e else ""), "", n.body, ""]
    if not d["notes"]:
        out += ["(none)", ""]
    out += ["## Evidence", "", "| file | sha256 | about | captured | description |", "|---|---|---|---|---|"]
    out += [f"| {_md(ev.filename)} | `{ev.sha256}` | {_md(e.value if e else '')} | {_md(_captured(ev))} | {_md(ev.description)} |"
            for ev, e in d["evidence"]]
    out += ["", "## Jobs", "", "| job | transform | status | started | result |", "|---|---|---|---|---|"]
    out += [f"| {j.id} | {_md(j.target)} | {j.status} | {_ts(j.started_at)[:16]} | {_md(j.result or j.error)} |"
            for j in d["jobs"]]
    out += ["", "## Activity log", "", "| time (UTC) | who | action | detail |", "|---|---|---|---|"]
    out += [f"| {a['ts'][:19]} | {_md(a['actor'])} | {a['action']} | {_md(a['detail'])} |" for a in reversed(d["activity"])]
    return "\n".join(out) + "\n"


def _captured(ev: Evidence) -> str:
    m = ev.meta or {}
    if not m.get("url"):
        return ""
    return f"{m.get('captured_at', '')} {m.get('final_url') or m['url']} (HTTP {m.get('status', '?')})"


CSS = """body{font:14px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;color:#111;padding:0 1rem}
h1{border-bottom:2px solid #333}h2{margin-top:2rem;border-bottom:1px solid #ccc}table{border-collapse:collapse;width:100%;margin:.5rem 0}
td,th{border:1px solid #ccc;padding:.25rem .5rem;text-align:left;vertical-align:top;font-size:13px}th{background:#f2f2f2}
code,pre{font-family:ui-monospace,monospace;font-size:12px}pre{background:#f6f6f6;padding:.5rem;white-space:pre-wrap}
.note{border-left:3px solid #888;padding-left:.75rem;margin:.75rem 0;white-space:pre-wrap}.muted{color:#666}
.c-confirmed{color:#166534;font-weight:600}.c-likely{color:#1d4ed8}.c-possible{color:#a16207}.c-none{color:#888}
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
             f"<h1>Case report: {e_(c.name)}</h1><p class=muted>Generated {e_(d['generated'])}"
             f"{' · confirmed findings only' if d['confirmed_only'] else ''}</p>",
             f"<p>{e_(c.description)}</p>" if c.description else "",
             ("<h2>Engagement</h2>" + table(["", ""], [[e_(k), e_(v)] for k, v in d["intake"]])) if d["intake"] else "",
             f"<h2>Scope</h2><pre>{e_(c.scope or '(no scope: unrestricted)')}</pre>",
             ]
    for sj in d["subjects"]:
        ent = sj["entity"]
        parts.append(f"<h2>Subject: {e_(ent.label or ent.value)}</h2><p class=muted>{e_(ent.type)} <code>{e_(ent.value)}</code></p>")
        for sec in sj["sections"]:
            parts.append(f"<h3>{e_(sec['title'])}</h3>" + table(["item", "how it links", "confidence", "note", "source"], [
                [f"<code>{e_(i['entity']['value'])}</code>", e_(" → ".join(i["path"])) + f" <span class=muted>({e_(i['via']['type'])})</span>",
                 f"<span class='c-{e_(i['via']['confidence'] or 'none')}'>{e_(CONF_LABEL.get(i['via']['confidence'], ''))}</span>",
                 e_(i["via"]["note"]), e_(i["via"]["origin"])] for i in sec["items"]]))
        if sj["ruled_out"]:
            parts.append(f"<p class=muted>{sj['ruled_out']} item(s) ruled out, see Ruled out.</p>")
    sfc = d["surface"]
    if sfc["assets"]:
        parts.append("<h2>Attack surface</h2>" + table(
            ["domain", "hosts", "IPs", "services", "URLs", "software", "findings", "criticality"],
            [[f"<code>{e_(a['domain']['value'])}</code>", str(a["hosts"]), str(a["ips"]), str(len(a["services"])),
              str(a["urls"]), str(len(a["software"])), str(len(a["vulns"])), e_(a["criticality"] or "-")] for a in sfc["assets"]]))
    if sfc["priority"]:
        parts.append("<h2>Priority findings</h2>" + table(["finding", "severity", "EPSS", "KEV", "priority"], [
            [f"{e_(v['label'])} <code>{e_(v['value'])}</code>", e_(v["severity"] or "-"),
             (f"{round(v['epss'] * 100, 1)}%" if v["epss"] is not None else "-"),
             ("yes (ransomware)" if v["ransomware"] else "yes" if v["kev"] else "-"), str(v["priority"])]
            for v in sfc["priority"][:50]]))
    if d["exploits"]:
        parts.append("<h2>Exploitation</h2><p class=muted>Record and plan only; the platform does not launch exploits.</p>"
                     + table(["title", "target", "status", "tool", "technique", "outcome"],
                             [[e_(x.title), e_(x.target), e_(EXPLOIT_STATUS.get(x.status, x.status)), e_(x.tool),
                               e_(x.technique), e_(x.outcome)] for x in d["exploits"]]))
    parts += ["<h2>Summary</h2>" + table(["type", "count"], [[e_(t), str(n)] for t, n in sorted(d["counts"].items())]),
              "<h2>Entities</h2>"]
    for t, items in sorted(d["grouped"].items()):
        parts.append(f"<h3>{e_(t)} ({len(items)})</h3>" +
                     table(["value", "details", "source"], [[f"<code>{e_(e.value)}</code>", e_(_attrs(e)), e_(e.source)] for e in items]))
    parts.append("<h2>Relationships</h2>" + table(["from", "relation", "to", "confidence", "note"],
                 [[e_(a.value), e_(e.type), e_(z.value), f"<span class='c-{e_(e.confidence or 'none')}'>{e_(CONF_LABEL.get(e.confidence, ''))}</span>",
                   e_(e.note)] for a, e, z in d["links"]]))
    if d["ruled_out"]:
        parts.append("<h2>Ruled out</h2><p class=muted>Links checked and found NOT to belong (e.g. a namesake).</p>" +
                     table(["from", "relation", "to", "why"], [[e_(a.value), e_(e.type), e_(z.value), e_(e.note)] for a, e, z in d["ruled_out"]]))
    parts.append("<h2>Notes</h2>" + ("".join(
        f"<div class=note><span class=muted>{e_(_ts(n.created_at)[:16])}{' about ' + e_(e.value) if e else ''}</span>"
        f"<br>{e_(n.body)}</div>" for n, e in d["notes"]) or "<p class=muted>none</p>"))
    parts.append("<h2>Evidence</h2>" + table(["file", "sha256", "about", "captured", "description"],
                 [[e_(ev.filename), f"<code>{ev.sha256}</code>", e_(e.value if e else ""), e_(_captured(ev)), e_(ev.description)]
                  for ev, e in d["evidence"]]))
    parts.append("<h2>Jobs</h2>" + table(["job", "transform", "status", "started", "result"],
                 [[str(j.id), e_(j.target), e_(j.status), e_(_ts(j.started_at)[:16]), e_(str(j.result or j.error))]
                  for j in d["jobs"]]))
    parts.append("<h2>Activity log</h2>" + table(["time (UTC)", "who", "action", "detail"],
                 [[e_(a["ts"][:19]), e_(a["actor"]), e_(a["action"]), e_(a["detail"])] for a in reversed(d["activity"])]))
    parts.append("</body></html>")
    return "".join(parts)
