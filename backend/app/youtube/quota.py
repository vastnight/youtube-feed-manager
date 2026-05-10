"""YouTube quota guard (plan §6a). Every API call goes through `YouTubeClient`, which asks
this guard first and records the units it spent."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.state import get_state, set_state
from app.youtube.models import QuotaUsage

PACIFIC = ZoneInfo("America/Los_Angeles")

COSTS = {
    "subscriptions.list": 1,
    "channels.list": 1,
    "playlistItems.list": 1,
    "videos.list": 1,
    "search.list": 100,  # never used (plan §4.2)
}


class QuotaError(Exception):
    pass


class QuotaLimitReached(QuotaError):
    pass


class QuotaPaused(QuotaError):
    """YouTube returned quotaExceeded; everything waits for the Pacific midnight reset."""


def today_pt(now: datetime | None = None) -> date:
    return (now or utcnow()).astimezone(PACIFIC).date()


def next_reset(now: datetime | None = None) -> datetime:
    local = (now or utcnow()).astimezone(PACIFIC)
    return datetime.combine(local.date() + timedelta(days=1), time.min, tzinfo=PACIFIC)


def units_today(db: Session) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(QuotaUsage.units), 0)).where(QuotaUsage.date_pt == today_pt())
    )
    return int(total or 0)


def by_operation_today(db: Session) -> dict[str, int]:
    rows = db.execute(
        select(QuotaUsage.operation, func.sum(QuotaUsage.units))
        .where(QuotaUsage.date_pt == today_pt())
        .group_by(QuotaUsage.operation)
    )
    return {op: int(units) for op, units in rows}


def limits(db: Session) -> tuple[int, int]:
    from app.settings.service import get_app_settings

    s = get_app_settings(db)
    return s.quota_soft_limit, s.quota_hard_limit


def paused_until(db: Session) -> datetime | None:
    raw = get_state(db, "quota_paused_until")
    if not raw:
        return None
    until = datetime.fromisoformat(raw)
    return until if until > utcnow() else None


def pause_until_reset(db: Session) -> None:
    set_state(db, "quota_paused_until", next_reset().isoformat())


def check(db: Session, estimated_units: int, *, manual: bool) -> None:
    """Raise if spending `estimated_units` now would cross a limit.

    Scheduled work stops at the soft limit; manual syncs may go on up to the hard limit."""
    if until := paused_until(db):
        raise QuotaPaused(f"YouTube quota exhausted; syncing resumes at {until.isoformat()}.")
    soft, hard = limits(db)
    limit = hard if manual else soft
    used = units_today(db)
    if used + estimated_units > limit:
        kind = "hard" if manual else "soft"
        raise QuotaLimitReached(
            f"This would use ~{estimated_units} units; {used} of the {kind} limit {limit} "
            "are already used today."
        )


def record(db: Session, operation: str, units: int) -> None:
    db.add(QuotaUsage(date_pt=today_pt(), operation=operation, units=units))
    db.commit()
