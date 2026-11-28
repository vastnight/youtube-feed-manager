"""Feed queries: filters in SQL, tag resolution and ranking in Python, keyset cursor."""

import base64
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.channels.models import Channel
from app.channels.router import MISSED_AFTER
from app.db import utcnow
from app.settings.service import get_app_settings
from app.tags.service import resolve_video_tags
from app.videos.models import Video
from app.videos.state import UserVideoState
from app.watch.models import WatchEvent

Format = Literal["video", "short", "any"]
StateFilter = Literal["any", "unwatched", "watched", "saved", "hidden"]
SortKey = Literal["relevance", "newest"]


@dataclass
class VideoQuery:
    format: Format = "video"
    channel_ids: list[str] = field(default_factory=list)
    tag_ids: list[int] = field(default_factory=list)
    published_after: datetime | None = None
    published_before: datetime | None = None
    state: StateFilter = "any"
    mood: str | None = None
    q: str = ""
    sort: SortKey = "newest"


@dataclass
class Row:
    video: Video
    channel: Channel
    state: UserVideoState | None
    tag_ids: set[int]
    score: int | None = None
    reasons: list[str] = field(default_factory=list)
    mood: str | None = None
    missed_channel: bool = False
    classified: bool = False


def _fts_ids(db: Session, q: str) -> set[str]:
    terms = [t.replace('"', "") for t in q.split() if t.strip('"')]
    if not terms:
        return set()
    match = " ".join(f'"{t}"*' for t in terms)
    rows = db.execute(
        text("SELECT video_id FROM videos_fts WHERE videos_fts MATCH :m"), {"m": match}
    )
    return {r[0] for r in rows}


def query_rows(db: Session, f: VideoQuery) -> list[Row]:
    settings = get_app_settings(db)
    stmt = (
        select(Video, Channel, UserVideoState)
        .join(Channel, Channel.id == Video.channel_id)
        .outerjoin(UserVideoState, UserVideoState.video_id == Video.id)
    )
    if f.format == "video":
        stmt = stmt.where(Video.format.in_(["video", "live", "premiere"]))
    elif f.format == "short":
        stmt = stmt.where(Video.format == "short")
    if f.channel_ids:
        stmt = stmt.where(Video.channel_id.in_(f.channel_ids))
    if f.published_after:
        stmt = stmt.where(Video.published_at >= f.published_after)
    if f.published_before:
        stmt = stmt.where(Video.published_at < f.published_before)
    if f.state == "hidden":
        stmt = stmt.where(UserVideoState.hidden_at.is_not(None))
    else:
        stmt = stmt.where(UserVideoState.hidden_at.is_(None))
        if f.state == "unwatched":
            stmt = stmt.where(UserVideoState.watched_at.is_(None))
        elif f.state == "watched":
            stmt = stmt.where(UserVideoState.watched_at.is_not(None))
        elif f.state == "saved":
            stmt = stmt.where(UserVideoState.saved_at.is_not(None))
    if f.q.strip():
        ids = _fts_ids(db, f.q)
        title_hits = {
            c.id for c in db.scalars(select(Channel).where(Channel.title.ilike(f"%{f.q}%")))
        }
        stmt = stmt.where(Video.id.in_(ids) | Video.channel_id.in_(title_hits))
    triples = db.execute(stmt).all()
    tags = resolve_video_tags(
        db, [(v.id, v.channel_id) for v, _, _ in triples], settings.tag_confidence_threshold
    )
    rows = [Row(v, c, s, tags[v.id]) for v, c, s in triples]
    if f.tag_ids:
        wanted = set(f.tag_ids)
        rows = [r for r in rows if r.tag_ids & wanted]
    _mark_missed(db, rows)
    for hook in enrich_hooks:
        rows = hook(db, rows, f)
    return rows


def _relevance(db: Session, rows: list[Row], f: VideoQuery) -> list[Row]:
    from app.videos import scoring

    return scoring.enrich(db, rows, f)


# Optional modules (mood, relevance) add fields and filters here.
enrich_hooks: list[Any] = [_relevance]


def _mark_missed(db: Session, rows: list[Row]) -> None:
    now = utcnow()
    last = dict(
        db.execute(
            select(WatchEvent.channel_id, WatchEvent.occurred_at)
            .where(WatchEvent.kind.in_(["opened", "watched"]))
            .order_by(WatchEvent.occurred_at)
        ).all()
    )
    for r in rows:
        seen = last.get(r.channel.id)
        r.missed_channel = bool(seen and now - seen >= MISSED_AFTER)


def sort_key(r: Row, sort: SortKey) -> tuple[Any, ...]:
    ts = r.video.published_at.timestamp()
    if sort == "relevance" and r.score is not None:
        return (-r.score, -ts, r.video.id)
    return (-ts, r.video.id)


def encode_cursor(key: tuple[Any, ...]) -> str:
    return base64.urlsafe_b64encode(json.dumps(list(key)).encode()).decode()


def decode_cursor(cursor: str) -> tuple[Any, ...] | None:
    try:
        return tuple(json.loads(base64.urlsafe_b64decode(cursor.encode())))
    except Exception:
        return None


def page(
    rows: list[Row], sort: SortKey, cursor: str | None, limit: int
) -> tuple[list[Row], str | None]:
    keyed = sorted(((sort_key(r, sort), r) for r in rows), key=lambda kr: kr[0])
    after = decode_cursor(cursor) if cursor else None
    if after is not None:
        keyed = [kr for kr in keyed if kr[0] > after]
    chunk = keyed[:limit]
    nxt = encode_cursor(chunk[-1][0]) if len(keyed) > limit else None
    return [r for _, r in chunk], nxt
