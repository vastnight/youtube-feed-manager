"""Subscription import: from the API (signed in) or from a Takeout subscriptions.csv."""

import csv
import io
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.channels.models import Channel
from app.db import utcnow
from app.youtube.client import YouTubeClient
from app.youtube.ids import is_channel_id, uploads_playlist_id


@dataclass
class ImportResult:
    total: int
    added: int
    unsubscribed: int


def _upsert(db: Session, channel_id: str, title: str) -> bool:
    ch = db.get(Channel, channel_id)
    if ch is None:
        db.add(
            Channel(
                id=channel_id,
                title=title,
                uploads_playlist_id=uploads_playlist_id(channel_id),
                is_subscribed=True,
            )
        )
        return True
    ch.is_subscribed = True
    if title and not ch.title:
        ch.title = title
    return False


def _sync_membership(db: Session, seen: dict[str, str]) -> ImportResult:
    added = sum(_upsert(db, cid, title) for cid, title in seen.items())
    unsubscribed = 0
    for ch in db.scalars(select(Channel).where(Channel.is_subscribed.is_(True))):
        if ch.id not in seen:
            ch.is_subscribed = False
            unsubscribed += 1
    db.commit()
    return ImportResult(total=len(seen), added=added, unsubscribed=unsubscribed)


def import_from_api(db: Session, yt: YouTubeClient) -> ImportResult:
    seen: dict[str, str] = {}
    for item in yt.my_subscriptions():
        snippet = item.get("snippet", {})
        cid = snippet.get("resourceId", {}).get("channelId", "")
        if is_channel_id(cid):
            seen[cid] = snippet.get("title", "")[:200]
    result = _sync_membership(db, seen)
    refresh_details(db, yt, list(seen))
    return result


def refresh_details(db: Session, yt: YouTubeClient, ids: list[str]) -> None:
    for item in yt.channels(ids):
        ch = db.get(Channel, item.get("id"))
        if ch is not None:
            apply_channel_item(ch, item)
    db.commit()


def apply_channel_item(ch: Channel, item: dict[str, Any]) -> None:
    snippet = item.get("snippet", {})
    stats = item.get("statistics", {})
    details = item.get("contentDetails", {})
    ch.title = snippet.get("title", ch.title)[:200]
    ch.description = snippet.get("description", "")[:5000]
    ch.handle = snippet.get("customUrl")
    thumbs = snippet.get("thumbnails", {})
    thumb = (thumbs.get("medium") or thumbs.get("default") or {}).get("url")
    if isinstance(thumb, str) and thumb.startswith("https://"):
        ch.thumbnail_url = thumb
    ch.subscriber_count_hidden = bool(stats.get("hiddenSubscriberCount"))
    count = stats.get("subscriberCount")
    ch.subscriber_count = int(count) if count and not ch.subscriber_count_hidden else None
    uploads = details.get("relatedPlaylists", {}).get("uploads")
    if uploads:
        ch.uploads_playlist_id = uploads
    ch.updated_at = utcnow()


MAX_CSV_BYTES = 5 * 1024 * 1024


def import_from_takeout_csv(db: Session, raw: bytes) -> ImportResult:
    """Takeout's subscriptions.csv: `Channel Id,Channel Url,Channel Title` (headers may be
    localised, so columns are read by position)."""
    if len(raw) > MAX_CSV_BYTES:
        raise ValueError("File too large for a subscriptions export.")
    text = raw.decode("utf-8-sig", errors="strict")
    seen: dict[str, str] = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 3 or not is_channel_id(row[0].strip()):
            continue  # header or malformed line
        seen[row[0].strip()] = row[2].strip()[:200]
    if not seen:
        raise ValueError("No channels found. Is this Takeout's subscriptions.csv?")
    return _sync_membership(db, seen)
