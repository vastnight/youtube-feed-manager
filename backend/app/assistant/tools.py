"""Read-only database tools for the channel chat (plan §1a.7, §9a): typed parameters, no
writes, no web access, no SQL text from the model."""

from collections import Counter
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.channels.models import Channel
from app.channels.router import channel_rows
from app.db import utcnow
from app.tags.models import Tag
from app.tags.service import channel_tag_map
from app.videos import service as videos
from app.watch.models import WatchEvent
from app.youtube.ids import is_channel_id

MAX_ROWS = 25


def _tag_id(db: Session, name: str | None) -> int | None:
    if not name:
        return None
    return db.scalar(select(Tag.id).where(Tag.name.ilike(name.strip())))


def _day(value: str | None, default: datetime) -> datetime:
    if not value:
        return default
    return datetime.combine(date.fromisoformat(value), time.min, tzinfo=default.tzinfo)


def list_tags(db: Session) -> list[str]:
    return [t.name for t in db.scalars(select(Tag).order_by(Tag.name))]


def search_channels(
    db: Session, query: str = "", tag: str | None = None, view: str = "all", limit: int = 15
) -> list[dict[str, Any]]:
    tid = _tag_id(db, tag)
    if tag and tid is None:
        return []
    names = {t.id: t.name for t in db.scalars(select(Tag))}
    out = []
    for r in channel_rows(db):
        if query and query.lower() not in r.title.lower():
            continue
        if tid is not None and tid not in r.tag_ids:
            continue
        if (view == "missed" and not r.missed) or (view == "quiet" and not r.quiet):
            continue
        out.append(
            {
                "channel_id": r.id,
                "title": r.title,
                "tags": [names[t] for t in r.tag_ids],
                "last_upload": r.last_upload_at.date().isoformat() if r.last_upload_at else None,
                "last_watched": r.last_watched_at.date().isoformat() if r.last_watched_at else None,
                "times_watched": r.watch_count,
                "unwatched_videos": r.unwatched_count,
            }
        )
    out.sort(key=lambda c: -int(str(c["times_watched"])))
    return out[: min(limit, MAX_ROWS)]


def watch_history(
    db: Session,
    start_date: str | None = None,
    end_date: str | None = None,
    tag: str | None = None,
    limit: int = 15,
) -> list[dict[str, Any]]:
    """Channels ranked by how often the user watched them in a period."""
    now = utcnow()
    start, end = (
        _day(start_date, now - timedelta(days=365)),
        _day(end_date, now) + timedelta(days=1),
    )
    rows = db.execute(
        select(WatchEvent.channel_id, func.count())
        .where(
            WatchEvent.kind.in_(["opened", "watched"]),
            WatchEvent.occurred_at >= start,
            WatchEvent.occurred_at < end,
            WatchEvent.channel_id.is_not(None),
        )
        .group_by(WatchEvent.channel_id)
    ).all()
    counts = Counter({str(cid): int(n) for cid, n in rows})
    tid = _tag_id(db, tag)
    tags_of = channel_tag_map(db)
    titles = dict(db.execute(select(Channel.id, Channel.title)).all())
    out = []
    for cid, n in counts.most_common():
        if tid is not None and tid not in tags_of.get(cid, set()):
            continue
        out.append({"channel_id": cid, "title": titles.get(cid, "(not subscribed)"), "views": n})
        if len(out) >= min(limit, MAX_ROWS):
            break
    return out


def similar_channels(db: Session, channel_id: str, limit: int = 10) -> list[dict[str, Any]]:
    if not is_channel_id(channel_id):
        return []
    tags_of = channel_tag_map(db)
    mine = tags_of.get(channel_id, set())
    titles = dict(db.execute(select(Channel.id, Channel.title)).all())
    scored = [
        (len(mine & t) / len(mine | t), cid)
        for cid, t in tags_of.items()
        if cid != channel_id and mine & t
    ]
    scored.sort(reverse=True)
    return [
        {"channel_id": c, "title": titles.get(c, ""), "overlap": round(s, 2)}
        for s, c in scored[: min(limit, MAX_ROWS)]
    ]


def unwatched_videos(
    db: Session,
    channel_id: str | None = None,
    tag: str | None = None,
    mood: str | None = None,
    max_minutes: int | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    q = videos.VideoQuery(
        state="unwatched",
        sort="relevance",
        channel_ids=[channel_id] if channel_id and is_channel_id(channel_id) else [],
        tag_ids=[t] if (t := _tag_id(db, tag)) else [],
        mood=mood,
    )
    rows = videos.query_rows(db, q)
    if max_minutes:
        rows = [r for r in rows if r.video.duration_s and r.video.duration_s <= max_minutes * 60]
    rows.sort(key=lambda r: videos.sort_key(r, "relevance"))
    return [
        {
            "video_id": r.video.id,
            "title": r.video.title,
            "channel": r.channel.title,
            "published": r.video.published_at.date().isoformat(),
            "minutes": round(r.video.duration_s / 60) if r.video.duration_s else None,
            "mood": r.mood,
            "match": r.score,
        }
        for r in rows[: min(limit, MAX_ROWS)]
    ]


def _obj(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": props,
        "required": required or [],
        "additionalProperties": False,
    }


DATE = {"type": "string", "description": "YYYY-MM-DD"}
TOOLS: list[dict[str, Any]] = [
    {"name": "list_tags", "description": "All tag names the user has.", "input_schema": _obj({})},
    {
        "name": "search_channels",
        "description": "Find subscribed channels by name substring, tag and view (all, missed = "
        "used to watch but not lately, quiet = no upload in 3+ months). Sorted by "
        "how often the user watched them.",
        "input_schema": _obj(
            {
                "query": {"type": "string"},
                "tag": {"type": "string"},
                "view": {"type": "string", "enum": ["all", "missed", "quiet"]},
                "limit": {"type": "integer"},
            }
        ),
    },
    {
        "name": "watch_history",
        "description": "Channels ranked by number of videos watched between two dates, optionally "
        "only channels with a tag. Defaults to the last 12 months.",
        "input_schema": _obj(
            {
                "start_date": DATE,
                "end_date": DATE,
                "tag": {"type": "string"},
                "limit": {"type": "integer"},
            }
        ),
    },
    {
        "name": "similar_channels",
        "description": "Channels sharing the most tags with one channel.",
        "input_schema": _obj(
            {"channel_id": {"type": "string"}, "limit": {"type": "integer"}}, ["channel_id"]
        ),
    },
    {
        "name": "unwatched_videos",
        "description": "Unwatched videos from the last 30 days, best match first. Filter by "
        "channel, tag, mood (light, neutral, heavy, not_heavy) and max length.",
        "input_schema": _obj(
            {
                "channel_id": {"type": "string"},
                "tag": {"type": "string"},
                "mood": {"type": "string", "enum": ["light", "neutral", "heavy", "not_heavy"]},
                "max_minutes": {"type": "integer"},
                "limit": {"type": "integer"},
            }
        ),
    },
]
for _t in TOOLS:
    _t["strict"] = True

FUNCS: dict[str, Any] = {
    "list_tags": list_tags,
    "search_channels": search_channels,
    "watch_history": watch_history,
    "similar_channels": similar_channels,
    "unwatched_videos": unwatched_videos,
}


def run_tool(db: Session, name: str, args: dict[str, Any]) -> Any:
    fn = FUNCS.get(name)
    if fn is None:
        raise ValueError(f"Unknown tool {name}")
    allowed = set(next(t for t in TOOLS if t["name"] == name)["input_schema"]["properties"])
    return fn(db, **{k: v for k, v in args.items() if k in allowed and v is not None})
