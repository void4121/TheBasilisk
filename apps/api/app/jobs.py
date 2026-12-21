"""In-process background jobs: one asyncio task per job, output persisted and fanned out live.

Design (docs/adr/0001-jobs.md): the app is one uvicorn process, so jobs run in its event loop.
No broker, no worker processes, no extra RAM. Each job's output lines get an increasing `seq`;
lines are buffered in memory and written to `job_logs` in small batches, and every live
subscriber (an SSE stream) gets each line as it is emitted.
"""
import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable

from sqlalchemy import delete, select, update

from . import case_files, config, events, graph, settings
from .db import SessionLocal
from .models import Job, JobLog, as_utc, now
from .sdk import _RUN, EdgeOut, EntityOut, InputEntity, LogLine, RunContext

FINAL_STATES = {"succeeded", "failed", "cancelled"}
TIMEOUT_PREFIX = "timed out"
MAX_LINE_CHARS = 4000
MAX_LINES = 20000
FLUSH_LINES = 50
FLUSH_SECONDS = 1.0
PRUNE_EVERY_SECONDS = 6 * 3600

Line = dict[str, Any]  # {"seq", "ts" (ISO string), "stream", "text"}


@dataclass
class _Live:
    """In-memory state of a job that has not finished yet."""
    case_id: int
    task: asyncio.Task | None = None
    seq: int = 0
    pending: list[Line] = field(default_factory=list)  # emitted, not yet written to the DB
    last_flush: float = field(default_factory=time.monotonic)
    subscribers: set[asyncio.Queue] = field(default_factory=set)
    secrets: list[str] = field(default_factory=list)  # the plugin's secret values, masked in output


def sweep_orphans() -> int:
    """Mark jobs left queued/running by a previous process as failed. Returns how many."""
    with SessionLocal() as db:
        res = db.execute(update(Job).where(Job.status.in_(["queued", "running"]))
                         .values(status="failed", error="interrupted by server restart", finished_at=now()))
        db.commit()
        return res.rowcount or 0


def prune_old_jobs(days: int | None = None) -> int:
    """Delete finished jobs (and their logs) older than `days` (default JOB_RETENTION_DAYS; 0 = never)."""
    days = config.JOB_RETENTION_DAYS if days is None else days
    if days <= 0:
        return 0
    cutoff = now() - timedelta(days=days)
    with SessionLocal() as db:
        old = select(Job.id).where(Job.status.in_(FINAL_STATES), Job.created_at < cutoff)
        db.execute(delete(JobLog).where(JobLog.job_id.in_(old)))
        res = db.execute(delete(Job).where(Job.id.in_(old)))
        db.commit()
        return res.rowcount or 0


def _describe(item: EntityOut | EdgeOut) -> str:
    if isinstance(item, EntityOut):
        return f"{item.type} {item.value}"
    return f"{item.source_value} -[{item.type}]-> {item.target_value}"


def _set(job_id: int, **values: Any) -> None:
    with SessionLocal() as db:
        db.execute(update(Job).where(Job.id == job_id).values(**values))
        db.commit()


class JobManager:
    """Starts, tracks, cancels and streams jobs. Use the module-level `manager`."""

    def __init__(self) -> None:
        self._live: dict[int, _Live] = {}
        self._sem: asyncio.Semaphore | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self._closing = False
        self._pruner: asyncio.Task | None = None

    def start(self) -> None:
        """Call once from the app lifespan (inside the event loop)."""
        self._sem = asyncio.Semaphore(config.MAX_JOBS)
        self.loop = asyncio.get_running_loop()  # for code in worker threads that needs to start jobs (automation)
        self._live.clear()
        self._closing = False
        sweep_orphans()
        self._pruner = asyncio.create_task(self._prune_forever())

    async def _prune_forever(self) -> None:
        while True:
            prune_old_jobs()
            await asyncio.sleep(PRUNE_EVERY_SECONDS)

    async def shutdown(self) -> None:
        """Cancel every unfinished job and wait for them to record their final state."""
        self._closing = True
        if self._pruner:
            self._pruner.cancel()
        tasks = [lv.task for lv in self._live.values() if lv.task]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def submit_transform(self, case_id: int, target: str, fn: Callable, inputs: list[InputEntity],
                         entity_ids: list[int], options: dict, timeout: float | None = None,
                         graph_id: int | None = None, auto: dict | None = None) -> Job:
        """Persist a queued job for an already validated (and scope-checked) transform and start it.

        Its results are shown in graph `graph_id` of the case (None = the main graph). `auto` = {"rule", "depth"} when
        an automation rule started it (ADR 0017)."""
        with SessionLocal() as db:
            job = Job(case_id=case_id, kind="transform", target=target,
                      params={"entity_ids": entity_ids, "options": options, "graph_id": graph_id,
                                  **({"auto": auto} if auto else {})})
            db.add(job)
            db.commit()
        live = _Live(case_id=case_id, secrets=[v for v in settings.secret_values(target.partition(".")[0]) if len(v) >= 4])
        self._live[job.id] = live
        live.task = asyncio.create_task(self._run_transform(job.id, target, fn, inputs, options,
                                                            timeout or config.TRANSFORM_TIMEOUT, graph_id,
                                                            (auto or {}).get("depth", 0)))
        live.task.add_done_callback(lambda _t, jid=job.id: self._finish_if_live(jid))
        return job

    def is_live(self, job_id: int) -> bool:
        return job_id in self._live

    def cancel(self, job_id: int) -> bool:
        """Request cancellation. False if the job is not queued/running in this process."""
        live = self._live.get(job_id)
        if not live or not live.task:
            return False
        live.task.cancel()
        return True

    async def wait(self, job_id: int) -> Job | None:
        """Wait until the job is final and return its row. Cancelling the waiter leaves the job running."""
        live = self._live.get(job_id)
        if live and live.task:
            await asyncio.wait({live.task})
        with SessionLocal() as db:
            return db.get(Job, job_id)

    def subscribe(self, job_id: int, after: int = 0) -> tuple[list[Line], asyncio.Queue | None]:
        """Return (lines with seq > after so far, queue of later lines or None if the job is final).

        The queue receives Line dicts and then None once the job is final. No await happens
        between registering the queue and reading the backlog, so no line is lost or repeated.
        """
        live = self._live.get(job_id)
        queue: asyncio.Queue | None = None
        if live:
            queue = asyncio.Queue()
            live.subscribers.add(queue)
        with SessionLocal() as db:
            rows = db.scalars(select(JobLog).where(JobLog.job_id == job_id, JobLog.seq > after)
                              .order_by(JobLog.seq)).all()
        backlog = [{"seq": r.seq, "ts": as_utc(r.ts).isoformat(), "stream": r.stream, "text": r.text} for r in rows]
        if live:
            backlog += [ln for ln in live.pending if ln["seq"] > after]
        return backlog, queue

    def unsubscribe(self, job_id: int, queue: asyncio.Queue) -> None:
        live = self._live.get(job_id)
        if live:
            live.subscribers.discard(queue)

    async def _run_transform(self, job_id: int, target: str, fn: Callable, inputs: list[InputEntity],
                             options: dict, timeout: float, graph_id: int | None = None, depth: int = 0) -> None:
        status, error, result = "failed", "", {}
        created: set[int] = set()
        _RUN.set(RunContext(target.partition(".")[0], self._live[job_id].case_id, job_id))  # task-local copy
        try:
            assert self._sem is not None, "JobManager.start() was not called"
            async with self._sem:
                _set(job_id, status="running", started_at=now())
                self._emit(job_id, "info", f"started {target} on {len(inputs)} entities")
                results: list = []
                async with asyncio.timeout(timeout):
                    async for item in fn(inputs, options):
                        if isinstance(item, LogLine):
                            self._emit(job_id, "stderr" if item.stream == "stderr" else "stdout", item.text)
                        elif isinstance(item, (EntityOut, EdgeOut)):
                            results.append(item)
                            self._emit(job_id, "result", _describe(item))
                with SessionLocal() as db:
                    result = graph.apply_results(db, self._live[job_id].case_id, results, f"transform:{target}",
                                                 graph_id, created)
                    db.commit()
                case_files.touch(self._live[job_id].case_id)
                if created:
                    events.emit("entities_added", case_id=self._live[job_id].case_id, entity_ids=sorted(created),
                                graph_id=graph_id, depth=depth, job_id=job_id)
                status = "succeeded"
        except asyncio.CancelledError:
            status, error = "cancelled", "server shut down" if self._closing else "cancelled by user"
        except TimeoutError:
            error = f"{TIMEOUT_PREFIX} after {timeout:g}s"
        except Exception as exc:  # plugin errors must not crash the API
            error = f"{type(exc).__name__}: {exc}"
        self._finish(job_id, status, result, error)

    def _emit(self, job_id: int, stream: str, text: str) -> None:
        live = self._live[job_id]
        if live.seq > MAX_LINES:
            return
        if live.seq == MAX_LINES:
            stream, text = "info", f"output truncated after {MAX_LINES} lines"
        live.seq += 1
        for secret in live.secrets:
            text = text.replace(secret, "••••")
        line = {"seq": live.seq, "ts": now().isoformat(), "stream": stream, "text": text[:MAX_LINE_CHARS]}
        live.pending.append(line)
        for q in live.subscribers:
            q.put_nowait(line)
        if len(live.pending) >= FLUSH_LINES or time.monotonic() - live.last_flush >= FLUSH_SECONDS:
            self._flush(job_id)

    def _flush(self, job_id: int) -> None:
        live = self._live[job_id]
        live.last_flush = time.monotonic()
        if not live.pending:
            return
        with SessionLocal() as db:
            db.add_all(JobLog(job_id=job_id, seq=ln["seq"], ts=datetime.fromisoformat(ln["ts"]),
                              stream=ln["stream"], text=ln["text"]) for ln in live.pending)
            db.commit()
        live.pending.clear()

    def _finish(self, job_id: int, status: str, result: dict, error: str) -> None:
        if job_id not in self._live:
            return
        for secret in self._live[job_id].secrets:
            error = error.replace(secret, "••••")
        self._emit(job_id, "info", f"{status}" + (f": {error}" if error else ""))
        self._flush(job_id)
        _set(job_id, status=status, result=result, error=error, finished_at=now())
        live = self._live.pop(job_id)
        for q in live.subscribers:
            q.put_nowait(None)

    def _finish_if_live(self, job_id: int) -> None:
        """Safety net: a task cancelled before its first step never runs its own except blocks."""
        if job_id in self._live:
            self._finish(job_id, "cancelled", {}, "cancelled before start")


manager = JobManager()
