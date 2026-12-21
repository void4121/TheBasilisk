"""Notes and evidence files for a case (ADR 0009)."""
import hashlib
import os
import re
import tempfile

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import activity, capture as web_capture, case_files, config, exif, graph
from ..db import get_session
from ..models import Entity, Evidence, Note, as_utc, now
from .cases import _case
from ..schemas import CaptureIn, EvidenceOut, ExifIn, ExifOut, NoteOut

router = APIRouter(prefix="/api/v1/cases/{case_id}", tags=["notes"])
CONTROL = re.compile(r"[\x00-\x1f\x7f/\\]")


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=100_000)
    entity_id: int | None = None


def _entity_check(db: Session, case_id: int, entity_id: int | None) -> None:
    if entity_id is not None:
        e = db.get(Entity, entity_id)
        if not e or e.case_id != case_id:
            raise HTTPException(404, "entity not found in this case")


def note_out(n: Note) -> dict:
    return {"id": n.id, "entity_id": n.entity_id, "body": n.body,
            "created_at": as_utc(n.created_at).isoformat(), "updated_at": as_utc(n.updated_at).isoformat()}


def evidence_out(e: Evidence) -> dict:
    return {"id": e.id, "entity_id": e.entity_id, "filename": e.filename, "description": e.description,
            "size": e.size, "sha256": e.sha256, "created_at": as_utc(e.created_at).isoformat(), "meta": e.meta or {}}


@router.get("/notes", response_model=list[NoteOut])
def list_notes(case_id: int, entity_id: int | None = None, db: Session = Depends(get_session)):
    """Notes of the case (newest first); with entity_id only that entity's notes."""
    _case(db, case_id)
    q = select(Note).where(Note.case_id == case_id)
    if entity_id is not None:
        q = q.where(Note.entity_id == entity_id)
    return [note_out(n) for n in db.scalars(q.order_by(Note.id.desc()))]


@router.post("/notes", response_model=NoteOut)
def add_note(case_id: int, body: NoteIn, request: Request, db: Session = Depends(get_session)):
    _case(db, case_id)
    _entity_check(db, case_id, body.entity_id)
    n = Note(case_id=case_id, entity_id=body.entity_id, body=body.body)
    db.add(n)
    activity.log(db, case_id, "note.add", body.body[:120], activity.actor(request))
    db.commit()
    case_files.touch(case_id)
    return note_out(n)


@router.put("/notes/{note_id}", response_model=NoteOut)
def edit_note(case_id: int, note_id: int, body: NoteIn, db: Session = Depends(get_session)):
    n = db.get(Note, note_id)
    if not n or n.case_id != case_id:
        raise HTTPException(404, "note not found")
    n.body, n.updated_at = body.body, now()
    db.commit()
    case_files.touch(case_id)
    return note_out(n)


@router.delete("/notes/{note_id}")
def delete_note(case_id: int, note_id: int, request: Request, db: Session = Depends(get_session)):
    n = db.get(Note, note_id)
    if not n or n.case_id != case_id:
        raise HTTPException(404, "note not found")
    activity.log(db, case_id, "note.delete", n.body[:120], activity.actor(request))
    db.delete(n)
    db.commit()
    case_files.touch(case_id)
    return {"deleted": note_id}


def _evidence_dir(case_id: int):
    path = config.DATA_DIR / "evidence" / f"case_{int(case_id)}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def clean_filename(name: str) -> str:
    name = CONTROL.sub("_", os.path.basename(name.strip()))[:255]
    if not name or name in {".", ".."}:
        raise HTTPException(400, "bad filename")
    return name


@router.get("/evidence", response_model=list[EvidenceOut])
def list_evidence(case_id: int, entity_id: int | None = None, db: Session = Depends(get_session)):
    _case(db, case_id)
    q = select(Evidence).where(Evidence.case_id == case_id)
    if entity_id is not None:
        q = q.where(Evidence.entity_id == entity_id)
    return [evidence_out(e) for e in db.scalars(q.order_by(Evidence.id.desc()))]


@router.put("/evidence", response_model=EvidenceOut)
async def upload_evidence(case_id: int, request: Request, filename: str = Query(..., max_length=1000),
                          entity_id: int | None = None, description: str = Query("", max_length=2000),
                          db: Session = Depends(get_session)):
    """Upload one file as the raw request body (no multipart). Stored once per content hash."""
    _case(db, case_id)
    _entity_check(db, case_id, entity_id)
    name = clean_filename(filename)
    folder = _evidence_dir(case_id)
    limit = config.EVIDENCE_MAX_MB * 1024 * 1024
    digest, size = hashlib.sha256(), 0
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".upload-")
    try:
        with os.fdopen(fd, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"file larger than {config.EVIDENCE_MAX_MB} MB")
                digest.update(chunk)
                f.write(chunk)
        if size == 0:
            raise HTTPException(400, "empty file")
        sha = digest.hexdigest()
        os.replace(tmp, folder / sha)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    ev = Evidence(case_id=case_id, entity_id=entity_id, filename=name, description=description, size=size, sha256=sha)
    db.add(ev)
    activity.log(db, case_id, "evidence.add", f"uploaded {name} sha256={sha}", activity.actor(request))
    db.commit()
    case_files.touch(case_id)
    return evidence_out(ev)


@router.get("/evidence/{evidence_id}/download")
def download_evidence(case_id: int, evidence_id: int, db: Session = Depends(get_session)):
    """Always served as a download (never rendered by the browser)."""
    ev = db.get(Evidence, evidence_id)
    if not ev or ev.case_id != case_id:
        raise HTTPException(404, "evidence not found")
    return FileResponse(_evidence_dir(case_id) / ev.sha256, media_type="application/octet-stream", filename=ev.filename,
                        headers={"X-Content-Type-Options": "nosniff"})


@router.delete("/evidence/{evidence_id}")
def delete_evidence(case_id: int, evidence_id: int, request: Request, db: Session = Depends(get_session)):
    ev = db.get(Evidence, evidence_id)
    if not ev or ev.case_id != case_id:
        raise HTTPException(404, "evidence not found")
    activity.log(db, case_id, "evidence.delete", f"deleted {ev.filename} sha256={ev.sha256}", activity.actor(request))
    sha = ev.sha256
    db.delete(ev)
    db.commit()
    case_files.touch(case_id)
    if not db.scalar(select(Evidence).where(Evidence.case_id == case_id, Evidence.sha256 == sha)):
        (_evidence_dir(case_id) / sha).unlink(missing_ok=True)
    return {"deleted": evidence_id}


@router.post("/evidence/{evidence_id}/metadata", response_model=ExifOut)
async def evidence_metadata(case_id: int, evidence_id: int, body: ExifIn, request: Request, db: Session = Depends(get_session)):
    """Read a file's EXIF/metadata with exiftool; optionally add a location entity from its GPS (ADR 0020)."""
    ev = db.get(Evidence, evidence_id)
    if not ev or ev.case_id != case_id:
        raise HTTPException(404, "evidence not found")
    try:
        res = await exif.read_exif(_evidence_dir(case_id) / ev.sha256)
    except (RuntimeError, FileNotFoundError) as e:
        raise HTTPException(400, str(e))
    created = None
    if body.create_location and res["gps"]:
        loc = graph.upsert_entity(db, case_id, "location", res["gps"]["value"],
                                  attrs={"maps": res["gps"]["maps_url"], "from_exif": ev.filename}, source="exif")
        db.flush()
        if ev.entity_id:
            graph.upsert_edge(db, case_id, ev.entity_id, loc.id, "photo_location", "exif")
        activity.log(db, case_id, "exif.location", f"{ev.filename}: {res['gps']['value']}", activity.actor(request))
        db.commit()
        case_files.touch(case_id)
        created = loc.id
    return {**res, "created_location": created}


def store_bytes(case_id: int, data: bytes) -> str:
    """Write bytes into the case's evidence folder (named by their SHA-256) and return the hash."""
    sha = hashlib.sha256(data).hexdigest()
    target = _evidence_dir(case_id) / sha
    if not target.exists():
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".capture-")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, target)
    return sha


@router.post("/captures", response_model=list[EvidenceOut])
async def capture_page(case_id: int, body: CaptureIn, request: Request, db: Session = Depends(get_session)):
    """Save a web page as evidence (ADR 0018): HTML, a screenshot (needs Chromium) and a manifest with the time,
    final URL, HTTP status and SHA-256 of each file. Attached to `entity_id`, or to a url entity for the page."""
    _case(db, case_id)
    _entity_check(db, case_id, body.entity_id)
    try:
        url = web_capture.check_url(body.url)
        got = await web_capture.capture(url)
    except web_capture.CaptureError as exc:
        raise HTTPException(400, str(exc)) from None
    entity_id = body.entity_id
    if entity_id is None:
        entity_id = graph.upsert_entity(db, case_id, "url", url).id
    elif (target := db.get(Entity, entity_id)) and target.value != url:  # an account whose value IS the URL needs no extra node
        page = graph.upsert_entity(db, case_id, "url", url)   # keep the page itself in the graph, linked
        graph.upsert_edge(db, case_id, entity_id, page.id, "captured_page", "capture")
    meta = {k: v for k, v in got["meta"].items() if k not in ("files", "headers", "user_agent")}
    out = []
    for name, data, part in got["files"]:
        sha = store_bytes(case_id, data)
        desc = (body.note + " | " if body.note else "") + f"Web capture of {url} at {meta['captured_at']} UTC ({part})"
        ev = Evidence(case_id=case_id, entity_id=entity_id, filename=name, description=desc[:2000], size=len(data), sha256=sha,
                      meta={**meta, "part": part})
        db.add(ev)
        out.append(ev)
    activity.log(db, case_id, "capture", f"captured {url} (status {meta.get('status', '?')}, {len(out)} files"
                 + (f"; {'; '.join(got['warnings'])}" if got["warnings"] else "") + ")", activity.actor(request))
    db.commit()
    case_files.touch(case_id)
    return [evidence_out(e) for e in out]
