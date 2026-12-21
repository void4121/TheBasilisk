"""Plain-text copies of every case in <data dir>/cases/ (ADR 0016), readable without the app.

Per case, folder `cases/<id>-<name>/`: case.txt (everything, human readable), entities.csv, links.csv and
report.md. Routes and jobs call touch(case_id) after changing a case; a background loop rewrites touched cases
a few seconds later, so a burst of changes costs one write. The database stays the source of truth: these
files are overwritten, never read back.
"""
import asyncio
import csv
import io
import json
import re
import shutil
import threading
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, report
from .db import SessionLocal
from .graphs import members
from .models import Case, CaseGraph, Entity

DELAY_SECONDS = 3.0
_dirty: set[int] = set()
_lock = threading.Lock()  # touch() is called from sync route handlers running in worker threads


def cases_dir() -> Path:
    return config.DATA_DIR / "cases"


def touch(case_id: int) -> None:
    """Mark a case as changed; its files are rewritten shortly."""
    with _lock:
        _dirty.add(case_id)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "case"


def case_folder(case: Case) -> Path:
    return cases_dir() / f"{case.id}-{_slug(case.name)}"


def _csv(rows: list[list[object]]) -> str:
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue()


def render_text(d: dict, graphs: list[tuple[CaseGraph, list[int]]], folder: Path) -> str:
    """case.txt: the whole case as plain text."""
    c, rule = d["case"], "=" * 72
    out = [rule, f"CASE {c.id}: {c.name}", f"written {d['generated']} (rewritten automatically on every change)", rule, ""]
    if c.description:
        out += [c.description, ""]
    if d["intake"]:
        out += ["ENGAGEMENT", *(f"  {k + ':':<16} {v}" for k, v in d["intake"]), ""]
    out += ["SCOPE", *(f"  {s}" for s in (c.scope.splitlines() or ["(none: unrestricted)"])), ""]
    for sj in d["subjects"]:
        out += [rule, f"SUBJECT: {sj['entity'].label or sj['entity'].value}  ({sj['entity'].type})", rule]
        for sec in sj["sections"]:
            out += ["", f"[{sec['title']}]"]
            out += [f"  {i['entity']['value']:<40} {report.CONF_LABEL.get(i['via']['confidence'], ''):<10} via {' -> '.join(i['path'][:-1])}"
                    + (f"  ({i['via']['note']})" if i["via"]["note"] else "") for i in sec["items"]]
        out.append("")
    out += ["SUMMARY", *(f"  {t:<14} {n}" for t, n in sorted(d["counts"].items())), ""]
    by_id = {e.id: e for items in d["grouped"].values() for e in items}
    for g, ids in graphs:
        out += [rule, f"GRAPH: {g.name}  ({len(ids)} entities)", rule]
        grouped: dict[str, list[Entity]] = defaultdict(list)
        for i in ids:
            if i in by_id:
                grouped[by_id[i].type].append(by_id[i])
        for t, items in sorted(grouped.items()):
            out += ["", f"[{t}] ({len(items)})"]
            for e in sorted(items, key=lambda x: x.value):
                label = f"  ({e.label})" if e.label and e.label != e.value else ""
                attrs = report._attrs(e)
                out.append(f"  {e.value}{label}" + (f"\n      {attrs}" if attrs else ""))
        shown = set(ids)
        links = [(a, e, z) for a, e, z in d["links"] if a.id in shown and z.id in shown]
        out += ["", f"LINKS ({len(links)})", *(f"  {a.value}  --{e.type}-->  {z.value}" + (f"  [{e.confidence}]" if e.confidence else "")
                                               + (f"  {e.note}" if e.note else "") for a, e, z in links), ""]
    sfc = d["surface"]
    if sfc["priority"]:
        out += [rule, "PRIORITY FINDINGS (worst first)", rule, ""]
        for v in sfc["priority"][:50]:
            flags = (["KEV-ransomware" if v["ransomware"] else "KEV"] if v["kev"] else []) + \
                    ([f"EPSS {round(v['epss'] * 100, 1)}%"] if v["epss"] is not None else [])
            out.append(f"  [{v['priority']:>3}] {v['value']:<22} {(v['severity'] or '-'):<9} {v['label']}"
                       + (f"  ({', '.join(flags)})" if flags else ""))
        out.append("")
    if d["exploits"]:
        out += [rule, "EXPLOITATION (record & plan only; the app never launches exploits)", rule, ""]
        for x in d["exploits"]:
            out.append(f"  [{x.status}] {x.title}" + (f"  target={x.target}" if x.target else "") + (f"  tool={x.tool}" if x.tool else ""))
            if x.technique:
                out.append(f"      technique: {x.technique}")
            if x.outcome:
                out.append(f"      outcome: {x.outcome}")
        out.append("")
    out += [rule, "NOTES", rule]
    for n, e in d["notes"]:
        out += ["", f"--- {report._ts(n.created_at)[:16]}" + (f" about {e.type} {e.value}" if e else ""), n.body]
    if not d["notes"]:
        out.append("(none)")
    out += ["", rule, "EVIDENCE (files in " + str(config.DATA_DIR / "evidence" / f"case_{c.id}") + ")", rule]
    out += [f"  {ev.filename}  sha256={ev.sha256}" + (f"  about {e.value}" if e else "") for ev, e in d["evidence"]] or ["(none)"]
    out += ["", f"This folder: {folder}", ""]
    return "\n".join(out)


def export_case(db: Session, case_id: int) -> Path | None:
    """Write the case's text files now. Returns the folder (None if the case no longer exists)."""
    case = db.get(Case, case_id)
    if case is None:
        return None
    d = report.report_data(db, case)
    shown = members(db, case_id)
    db.commit()  # members() may have created the main graph
    names = {g.id: g for g in db.scalars(select(CaseGraph).where(CaseGraph.case_id == case_id).order_by(CaseGraph.id))}
    graphs = [(names[gid], ids) for gid, ids in sorted(shown.items())]
    in_graphs: dict[int, list[str]] = defaultdict(list)
    for g, ids in graphs:
        for i in ids:
            in_graphs[i].append(g.name)
    folder = case_folder(case)
    for old in cases_dir().glob(f"{case.id}-*"):  # the case was renamed: drop the folder with the old name
        if old != folder and old.is_dir():
            shutil.rmtree(old)
    folder.mkdir(parents=True, exist_ok=True)
    ents = [e for items in d["grouped"].values() for e in items]
    files = {
        "case.txt": render_text(d, graphs, folder),
        "entities.csv": _csv([["id", "type", "value", "label", "source", "criticality", "graphs", "attrs"]] +
                             [[e.id, e.type, e.value, e.label, e.source, e.criticality, "; ".join(in_graphs[e.id]), json.dumps(e.attrs)] for e in ents]),
        "links.csv": _csv([["from_type", "from", "link", "to_type", "to", "confidence", "note"]] +
                          [[a.type, a.value, e.type, z.type, z.value, e.confidence, e.note] for a, e, z in d["links"] + d["ruled_out"]]),
        "report.md": report.render_markdown(d),
    }
    for name, text in files.items():
        tmp = folder / f".{name}.tmp"
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(folder / name)  # atomic: a reader never sees half a file
    return folder


def export_all() -> int:
    """Write every case (used at startup so the folder always matches the database)."""
    with SessionLocal() as db:
        ids = list(db.scalars(select(Case.id)))
        for i in ids:
            export_case(db, i)
    return len(ids)


def flush() -> list[int]:
    """Write every touched case now; returns their ids."""
    with _lock:
        ids = sorted(_dirty)
        _dirty.clear()
    with SessionLocal() as db:
        for i in ids:
            export_case(db, i)
    return ids


async def run_forever() -> None:
    """Background loop started by the app: write touched cases every few seconds. Errors are printed, never raised
    (a full disk must not take the API down)."""
    try:
        await asyncio.to_thread(export_all)
    except Exception as exc:  # noqa: BLE001
        print(f"case_files: initial export failed: {exc!r}")
    while True:
        await asyncio.sleep(DELAY_SECONDS)
        if _dirty:
            try:
                await asyncio.to_thread(flush)
            except Exception as exc:  # noqa: BLE001
                print(f"case_files: export failed at {datetime.now():%H:%M:%S}: {exc!r}")
