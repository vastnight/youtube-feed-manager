"""Job definitions and the in-process scheduler (APScheduler)."""

import contextlib
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.auth.service import AuthExpired
from app.db import session_factory
from app.jobs import runner
from app.settings.service import get_app_settings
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
    global _scheduler
    with session_factory()() as db:
        minutes = get_app_settings(db).sync_interval_minutes
    _scheduler = BackgroundScheduler()
    _scheduler.add_job(_scheduled, "interval", minutes=minutes, args=["sync"], id="sync")
    _scheduler.add_job(_scheduled, "interval", hours=24, args=["prune"], id="prune")
    _scheduler.start()


def reschedule(minutes: int) -> None:
    if _scheduler:
        _scheduler.reschedule_job("sync", trigger="interval", minutes=minutes)


def stop_scheduler() -> None:
    if _scheduler:
        _scheduler.shutdown(wait=False)
