"""Job endpoints: start, history, detail, cancel, and live output over Server-Sent Events."""
import asyncio
import json
from typing import AsyncIterator

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import activity, jobs
from ..db import SessionLocal, get_session
from ..models import Job
from ..schemas import JobOut, RunIn
from .cases import _case, start_transform_job

router = APIRouter(prefix="/api/v1", tags=["jobs"])
KEEPALIVE_SECONDS = 15.0


def _job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "job not found")
    return job


@router.post("/cases/{case_id}/jobs", response_model=JobOut, status_code=202)
async def create_job(case_id: int, body: RunIn, request: Request, db: Session = Depends(get_session)):
    """Start a transform in the background. Same validation and scope check as a sync run."""
    return start_transform_job(db, case_id, body, who=activity.actor(request))


@router.get("/cases/{case_id}/jobs", response_model=list[JobOut])
def list_jobs(case_id: int, limit: int = Query(50, ge=1, le=500), before_id: int | None = None,
              db: Session = Depends(get_session)):
    """Job history, newest first. Page with `before_id` = the last id you received."""
    _case(db, case_id)
    q = select(Job).where(Job.case_id == case_id)
    if before_id is not None:
        q = q.where(Job.id < before_id)
    return db.scalars(q.order_by(Job.id.desc()).limit(limit)).all()


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_session)):
    return _job(db, job_id)


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
async def cancel_job(job_id: int, db: Session = Depends(get_session)):
    """Cancel a queued or running job and return its final state. 409 if it already finished."""
    _job(db, job_id)
    if not jobs.manager.cancel(job_id):
        raise HTTPException(409, "job is not running")
    return await jobs.manager.wait(job_id)


def _sse(event: str, data: dict, event_id: int | None = None) -> str:
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _events(job_id: int, after: int) -> AsyncIterator[str]:
    backlog, queue = jobs.manager.subscribe(job_id, after)
    try:
        for line in backlog:
            yield _sse("log", line, line["seq"])
        while queue is not None:
            try:
                line = await asyncio.wait_for(queue.get(), KEEPALIVE_SECONDS)
            except TimeoutError:
                yield ": keepalive\n\n"
                continue
            if line is None:
                break
            yield _sse("log", line, line["seq"])
    finally:
        if queue is not None:
            jobs.manager.unsubscribe(job_id, queue)
    with SessionLocal() as db:
        job = db.get(Job, job_id)
    yield _sse("status", JobOut.model_validate(job).model_dump(mode="json"))


@router.get("/jobs/{job_id}/stream")
def stream_job(job_id: int, after: int = Query(0, ge=0), last_event_id: int | None = Header(None),
               db: Session = Depends(get_session)):
    """SSE: `log` events (id = seq) from after `after`/Last-Event-ID, then one final `status` event.

    The stream always ends with `status`; clients should close their EventSource on it,
    otherwise the browser reconnects with Last-Event-ID and receives just the status again.
    """
    _job(db, job_id)
    start = max(after, last_event_id or 0)
    return StreamingResponse(_events(job_id, start), media_type="text/event-stream; charset=utf-8",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
