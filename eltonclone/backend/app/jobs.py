"""Run queue, scheduler and locks, all kept in the metadata database (no Redis needed).

Life of a run: the Run button or the scheduler enqueue it ("queued") -> a worker claims it ("running", respecting
the limits below) and heartbeats while it runs -> success / failed / terminated. A failed run is queued again
after a delay while retries remain, unless the error is one a retry cannot fix (bad key, no access...).

Limits: WORKER_CONCURRENCY runs per worker process, MAX_RUNS_PER_SOURCE runs per source data source (same
token / API key, so its rate limit), and one run at a time writing a given BigQuery table (`table_lock`).
"""
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError

from . import config
from .db import IS_SQLITE, SessionLocal
from .models import Pipeline, PipelineRun, RunLock
from .schedule import next_fire

ACTIVE = ("queued", "running")
# Errors a retry cannot fix: the user has to change something first.
PERMANENT = ("not authorized", "api key", "no access to this feature", "cannot run yet", "not created by this platform",
             "permission", "invalid custom schedule", "not supported yet", "token expired", "re-authoriz", "terminated by user")
_claim_lock = threading.Lock()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


def has_active_run(db, pipeline_id: int) -> bool:
    return bool(db.scalar(select(func.count(PipelineRun.id)).where(
        PipelineRun.pipeline_id == pipeline_id, PipelineRun.status.in_(ACTIVE))))


def enqueue(db, p: Pipeline, conf: dict, run_type: str, *, attempt: int = 1, not_before: datetime | None = None,
            dag_run_id: str | None = None) -> PipelineRun:
    now = utcnow()
    r = PipelineRun(pipeline_id=p.id, dag_run_id=dag_run_id or f"{run_type}__{now.isoformat()}", run_type=run_type,
                    status="queued", start_time=now, conf=conf, attempt=attempt, not_before=not_before, tasks=[])
    db.add(r)
    if p.status not in ACTIVE:
        p.status = "queued"
    db.commit()
    return r


# ---------- worker side ----------

def claim(worker_id: str) -> int | None:
    """Take the oldest runnable queued run; the conditional UPDATE makes it safe with several workers."""
    with _claim_lock, SessionLocal() as db:
        now = utcnow()
        q = (select(PipelineRun).where(PipelineRun.status == "queued",
                                       or_(PipelineRun.not_before.is_(None), PipelineRun.not_before <= now))
             .order_by(PipelineRun.id).limit(100))
        if not IS_SQLITE:
            q = q.with_for_update(skip_locked=True)
        candidates = db.scalars(q).all()
        busy = dict(db.execute(
            select(Pipeline.source_datasource_id, func.count(PipelineRun.id))
            .join(Pipeline, Pipeline.id == PipelineRun.pipeline_id)
            .where(PipelineRun.status == "running").group_by(Pipeline.source_datasource_id)).all())
        for r in candidates:
            p = db.get(Pipeline, r.pipeline_id)
            if p is None:
                continue
            if busy.get(p.source_datasource_id, 0) >= config.MAX_RUNS_PER_SOURCE:
                continue  # this token / API key is already busy: try another connection
            if db.scalar(select(func.count(PipelineRun.id)).where(
                    PipelineRun.pipeline_id == p.id, PipelineRun.status == "running")):
                continue  # never two runs of the same connection at once
            res = db.execute(update(PipelineRun).where(PipelineRun.id == r.id, PipelineRun.status == "queued")
                             .values(status="running", worker=worker_id, heartbeat_at=now, start_time=now))
            if res.rowcount == 1:
                p.status, p.last_run = "running", now
                db.commit()
                return r.id
        db.commit()
        return None


def heartbeat(run_ids: list[int]):
    if not run_ids:
        return
    with SessionLocal() as db:
        db.execute(update(PipelineRun).where(PipelineRun.id.in_(run_ids), PipelineRun.status == "running")
                   .values(heartbeat_at=utcnow()))
        db.commit()


def reap_lost_runs():
    """Runs whose worker stopped heartbeating (process killed, server restarted) are failed, then retried."""
    limit = utcnow() - timedelta(seconds=config.HEARTBEAT_TIMEOUT_SECONDS)
    with SessionLocal() as db:
        lost = db.scalars(select(PipelineRun).where(
            PipelineRun.status == "running",
            or_(PipelineRun.heartbeat_at < limit, PipelineRun.heartbeat_at.is_(None) & (PipelineRun.start_time < limit)))).all()
        for r in lost:
            now = utcnow()
            r.status, r.end_time, r.error_message = "failed", now, "Interrupted: the worker running it stopped"
            r.duration = (now - _aware(r.start_time)).total_seconds()
            r.tasks = [{**t, "status": "failed" if t.get("status") == "running" else
                        ("upstream_failed" if t.get("status") is None else t.get("status"))} for t in r.tasks or []]
            p = db.get(Pipeline, r.pipeline_id)
            if p and p.status == "running":
                p.status = "failed"
            db.commit()
            if p:
                maybe_retry(db, p, r)
        # Locks held by runs that are no longer running.
        db.execute(delete(RunLock).where(~RunLock.run_id.in_(select(PipelineRun.id).where(PipelineRun.status == "running"))))
        db.commit()


def maybe_retry(db, p: Pipeline, r: PipelineRun) -> PipelineRun | None:
    """Queue a scheduled run again after a growing delay, while Max retry attempts allows and a retry can help.

    Runs started by hand are not retried on their own: whoever pressed Run sees the error and decides.
    """
    if r.run_type != "scheduled" or r.status != "failed" or not p.is_active or has_active_run(db, p.id):
        return None
    attempt, allowed = r.attempt or 1, p.max_retry_attempts or 0
    if attempt > allowed:
        return None
    msg = (r.error_message or "").lower()
    if any(m in msg for m in PERMANENT):
        return None
    delay = timedelta(minutes=config.RETRY_DELAY_MINUTES * attempt)
    retry = enqueue(db, p, r.conf or {"run_type": r.run_type}, r.run_type, attempt=attempt + 1,
                    not_before=utcnow() + delay, dag_run_id=f"retry{attempt}__{r.dag_run_id}")
    return retry


# ---------- scheduler ----------

def schedule_tick(now: datetime | None = None, preflight=None) -> list[int]:
    """Enqueue every connection whose next scheduled time has passed; returns the queued run ids.

    A connection still running (or queued) when its time comes gets a "skipped" run instead of piling up.
    Missed times while the scheduler was down run once, not once per missed slot.
    """
    now = now or utcnow()
    queued = []
    with SessionLocal() as db:
        due = db.scalars(select(Pipeline).where(Pipeline.is_active, Pipeline.schedule_enabled,
                                                Pipeline.cron_resolved.is_not(None))).all()
        for p in due:
            if not p.cron_resolved:
                continue
            nxt = _aware(p.next_run)
            if nxt is None:
                p.next_run = next_fire(p.cron_resolved, p.id, now)
                continue
            if nxt > now:
                continue
            p.next_run = next_fire(p.cron_resolved, p.id, now)
            stamp = f"scheduled__{nxt.isoformat()}"
            if has_active_run(db, p.id):
                db.add(PipelineRun(pipeline_id=p.id, dag_run_id=stamp, run_type="scheduled", status="skipped",
                                   start_time=now, end_time=now, duration=0, tasks=[],
                                   error_message="Skipped: the previous run was still running"))
                continue
            problems = preflight(p) if preflight else []
            if problems:
                db.add(PipelineRun(pipeline_id=p.id, dag_run_id=stamp, run_type="scheduled", status="failed",
                                   start_time=now, end_time=now, duration=0, tasks=[],
                                   error_message="Cannot run yet: " + "; ".join(problems)))
                p.status, p.last_run = "failed", now
                continue
            queued.append(enqueue(db, p, {"run_type": "scheduled"}, "scheduled", dag_run_id=stamp).id)
        db.commit()
    return queued


# ---------- locks ----------

@contextmanager
def table_lock(name: str, run_id: int, should_stop=lambda: False, log=lambda m: None, poll: float = 3):
    """Hold `name` while loading: two runs never DELETE/MERGE the same BigQuery table at the same time."""
    waited = False
    while True:
        with SessionLocal() as db:
            try:
                db.add(RunLock(name=name, run_id=run_id, acquired_at=utcnow()))
                db.commit()
                break
            except IntegrityError:
                db.rollback()
                holder = db.get(RunLock, name)
                if holder and holder.run_id == run_id:
                    break
                alive = holder and db.scalar(select(PipelineRun.status).where(PipelineRun.id == holder.run_id)) == "running"
                if holder and not alive:
                    db.delete(holder)  # left behind by a run that ended without releasing it
                    db.commit()
                    continue
        if not waited:
            log(f"Waiting for {name}: another run is loading it")
            waited = True
        if should_stop():
            from .runner.facebook_ads import Cancelled
            raise Cancelled()
        time.sleep(poll)
    try:
        yield
    finally:
        with SessionLocal() as db:
            db.execute(delete(RunLock).where(RunLock.name == name, RunLock.run_id == run_id))
            db.commit()
