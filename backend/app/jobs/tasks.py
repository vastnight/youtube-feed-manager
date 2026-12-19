"""Job definitions and the in-process scheduler (APScheduler)."""

import contextlib
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.auth.service import AuthExpired
from app.jobs import runner
from app.youtube import quota, sync

log = logging.getLogger(__name__)


@runner.register("sync")
def sync_job(manual: bool = False) -> runner.JobFn:
    def fn(db: Session, progress: runner.Progress) -> str:
        try:
            summary = sync.full_sync(db, manual=manual, progress=progress)
        except AuthExpired:
            return "Sign-in expired: syncing is paused until you sign in again."
        except quota.QuotaError as e:
            return f"Stopped: {e}"
        for hook in runner.after_sync_hooks:
            hook(db, progress)
        return summary

    return fn


@runner.register("prune")
def prune_job() -> runner.JobFn:
    def fn(db: Session, progress: runner.Progress) -> str:
        return f"Removed {sync.prune(db)} videos older than the window."

    return fn


_scheduler: BackgroundScheduler | None = None


def _scheduled(kind: str) -> None:
    with contextlib.suppress(runner.JobBusy):
        runner.start(kind)


def start_scheduler() -> None:
    """Syncing is manual (the Sync button). Only the daily prune runs on a schedule: it's local
    cleanup that keeps YouTube data within the 30-day policy (plan §4.5)."""
    global _scheduler
    _scheduler = BackgroundScheduler()
    _scheduler.add_job(_scheduled, "interval", hours=24, args=["prune"], id="prune")
    _scheduler.start()


def stop_scheduler() -> None:
    if _scheduler:
        _scheduler.shutdown(wait=False)
