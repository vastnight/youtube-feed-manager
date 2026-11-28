"""Google Takeout watch-history.json import (plan §4.6). Strict parsing, size-limited."""

import json
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import parse_qs, urlparse

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.videos.models import Video
from app.watch.models import WatchEvent
from app.watch.service import state_for
from app.youtube.ids import is_channel_id, is_video_id

MAX_BYTES = 60 * 1024 * 1024


@dataclass
class TakeoutResult:
    total: int
    added: int
    matched: int


def _video_id(url: str) -> str | None:
    u = urlparse(url)
    if u.hostname not in {"www.youtube.com", "youtube.com", "m.youtube.com", "music.youtube.com"}:
        return None
    vid = parse_qs(u.query).get("v", [""])[0]
    return vid if is_video_id(vid) else None


def _channel_id(item: dict[str, object]) -> str | None:
    subs = item.get("subtitles")
    if isinstance(subs, list) and subs and isinstance(subs[0], dict):
        url = str(subs[0].get("url", ""))
        cid = url.rstrip("/").rsplit("/", 1)[-1]
        return cid if is_channel_id(cid) else None
    return None


def import_watch_history(db: Session, raw: bytes) -> TakeoutResult:
    if len(raw) > MAX_BYTES:
        raise ValueError("File too large.")
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, list):
        raise ValueError("This doesn't look like Takeout's watch-history.json.")
    events: list[tuple[str, str | None, datetime]] = []
    for item in data:
        if not isinstance(item, dict) or not isinstance(item.get("titleUrl"), str):
            continue
        vid = _video_id(item["titleUrl"])
        when = item.get("time")
        if not vid or not isinstance(when, str):
            continue
        try:
            at = datetime.fromisoformat(when.replace("Z", "+00:00"))
        except ValueError:
            continue
        events.append((vid, _channel_id(item), at))
    if not events and data:
        raise ValueError("No YouTube videos found in this file.")

    existing = set()
    keys = [(v, a.replace(tzinfo=None)) for v, _, a in events]
    for i in range(0, len(keys), 400):
        existing |= {
            (v, a.replace(tzinfo=None))
            for v, a in db.execute(
                select(WatchEvent.video_id, WatchEvent.occurred_at).where(
                    WatchEvent.source == "takeout",
                    tuple_(WatchEvent.video_id, WatchEvent.occurred_at).in_(keys[i : i + 400]),
                )
            )
        }
    added = 0
    for vid, cid, at in events:
        if (vid, at.replace(tzinfo=None)) in existing:
            continue  # re-importing the same file is a no-op
        db.add(
            WatchEvent(
                video_id=vid, channel_id=cid, kind="watched", source="takeout", occurred_at=at
            )
        )
        added += 1
    latest: dict[str, datetime] = {}
    for vid, _, at in events:
        latest[vid] = max(at, latest.get(vid, at))
    matched = 0
    ids = list(latest)
    for i in range(0, len(ids), 900):
        for v in db.scalars(select(Video).where(Video.id.in_(ids[i : i + 900]))):
            st = state_for(db, v.id)
            st.watched_at = st.watched_at or latest[v.id]
            matched += 1
    db.commit()
    return TakeoutResult(total=len(events), added=added, matched=matched)
