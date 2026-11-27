"""Background jobs: each run is a row in `jobs` so the UI can show status and progress."""

import logging
import threading
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import session_factory, utcnow
from app.jobs.models import Job

log = logging.getLogger(__name__)
Progress = Callable[[int, int, str], None]
JobFn = Callable[[Session, Progress], str]
# Called after each sync (e.g. AI classification); registered by optional modules.
after_sync_hooks: list[Callable[[Session, Progress], None]] = []

_running: set[str] = set()
_lock = threading.Lock()
_registry: dict[str, Callable[..., JobFn]] = {}


class JobBusy(Exception):
    pass


def register(kind: str) -> Callable[[Callable[..., JobFn]], Callable[..., JobFn]]:
    def deco(factory: Callable[..., JobFn]) -> Callable[..., JobFn]:
        _registry[kind] = factory
        return factory

    return deco


def start(kind: str, payload: dict[str, Any] | None = None, *, wait: bool = False) -> int:
    """Start a registered job in a thread (or inline with wait=True). One run per kind."""
    payload = payload or {}
    fn = _registry[kind](**payload)
    with _lock:
        if kind in _running:
            raise JobBusy(f"A {kind} job is already running.")
        _running.add(kind)
    with session_factory()() as db:
        job = Job(kind=kind, payload=payload, status="queued")
        db.add(job)
        db.commit()
        job_id = job.id
    t = threading.Thread(target=_run, args=(job_id, kind, fn), daemon=True)
    t.start()
    if wait:
        t.join()
    return job_id


def _run(job_id: int, kind: str, fn: JobFn) -> None:
    try:
        with session_factory()() as db:
            job = db.get(Job, job_id)
            assert job is not None
            job.status, job.started_at = "running", utcnow()
            db.commit()

            def progress(done: int, total: int, message: str) -> None:
                job.progress, job.total, job.message = done, total, message[:300]
                db.commit()

            try:
                summary = fn(db, progress)
                db.rollback()
                job.status, job.message = "done", summary[:1000]
            except Exception as e:  # noqa: BLE001 - recorded on the job for the UI
                db.rollback()
                log.exception("job %s failed", kind)
                job.status, job.error = "failed", str(e)[:1000]
            job.finished_at = utcnow()
            db.commit()
    finally:
        with _lock:
            _running.discard(kind)


def is_running(kind: str) -> bool:
    return kind in _running


def recent(db: Session, limit: int = 20) -> list[Job]:
    return list(db.scalars(select(Job).order_by(Job.id.desc()).limit(limit)))
