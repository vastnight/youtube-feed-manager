"""The collector (plan §3, §4.2): knows YouTube, nothing about tags or LLMs."""

import asyncio
import logging
import statistics
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import http
from app.auth import service as auth
from app.channels import importer
from app.channels.models import Channel
from app.db import utcnow
from app.settings.service import get_app_settings
from app.state import get_state, set_state
from app.videos.models import Video
from app.youtube import quota
from app.youtube.client import YouTubeClient
from app.youtube.ids import is_channel_id, shorts_playlist_id
from app.youtube.parse import RssEntry, detect_format, parse_dt, parse_duration, parse_rss

log = logging.getLogger(__name__)
Progress = Callable[[int, int, str], None]
RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={}"


def window_start(db: Session) -> datetime:
    return utcnow() - timedelta(days=get_app_settings(db).window_days)


def signed_in(db: Session) -> bool:
    return bool(auth.status(db)["status"] == "signed_in")


# --- enrichment ---------------------------------------------------------------------


def apply_video_item(v: Video, item: dict[str, Any], short_ids: set[str]) -> None:
    sn = item.get("snippet", {})
    st = item.get("statistics", {})
    v.title = sn.get("title", v.title)[:300]
    v.description = sn.get("description", v.description or "")[:5000]
    if sn.get("publishedAt"):
        v.published_at = parse_dt(sn["publishedAt"])
    v.duration_s = parse_duration(item.get("contentDetails", {}).get("duration"))
    v.format, v.format_source = detect_format(item, short_ids)
    for field, key in (
        ("view_count", "viewCount"),
        ("like_count", "likeCount"),
        ("comment_count", "commentCount"),
    ):
        if key in st:
            setattr(v, field, int(st[key]))
    v.yt_category_id = sn.get("categoryId")
    v.yt_tags = list(sn.get("tags", []))[:30]
    v.default_language = sn.get("defaultAudioLanguage") or sn.get("defaultLanguage")
    v.stats_updated_at = utcnow()


def enrich(db: Session, yt: YouTubeClient, ids: list[str], *, check_shorts: bool = True) -> int:
    if not ids:
        return 0
    items = yt.videos(ids)
    short_ids: set[str] = set()
    if check_shorts:
        # Shorts playlist trick, only for channels with short-length candidates (1 unit each).
        candidates = {
            it["snippet"]["channelId"]
            for it in items
            if (parse_duration(it.get("contentDetails", {}).get("duration")) or 999) <= 180
        }
        for cid in candidates:
            if is_channel_id(cid):
                page = yt.playlist_page(shorts_playlist_id(cid))
                short_ids |= {p["contentDetails"]["videoId"] for p in page.get("items", [])}
    for item in items:
        cid = item.get("snippet", {}).get("channelId")
        if db.get(Channel, cid) is None:
            continue
        v = db.get(Video, item["id"])
        if v is None:
            v = Video(id=item["id"], channel_id=cid, published_at=utcnow())
            db.add(v)
        apply_video_item(v, item, short_ids)
    db.commit()
    return len(items)


# --- backfill (first import) --------------------------------------------------------


def backfill_channel(db: Session, yt: YouTubeClient, ch: Channel) -> list[str]:
    start = window_start(db)
    ids: list[str] = []
    page_token: str | None = None
    while ch.uploads_playlist_id:
        page = yt.playlist_page(ch.uploads_playlist_id, page_token)
        items = page.get("items", [])
        oldest_in_window = True
        for it in items:
            cd = it.get("contentDetails", {})
            published = cd.get("videoPublishedAt")
            if published and parse_dt(published) >= start:
                ids.append(cd["videoId"])
            else:
                oldest_in_window = False
        page_token = page.get("nextPageToken")
        # Only very active channels need page 2+ (plan §4.2).
        if not page_token or not oldest_in_window:
            break
    ch.last_synced_at = utcnow()
    db.commit()
    return [i for i in ids if db.get(Video, i) is None]


# --- RSS refresh (0 quota) ---------------------------------------------------------


async def _fetch_feeds(channel_ids: list[str]) -> dict[str, str]:
    sem = asyncio.Semaphore(8)
    out: dict[str, str] = {}
    async with http.async_client(timeout=15) as client:

        async def one(cid: str) -> None:
            async with sem:
                try:
                    r = await client.get(RSS_URL.format(cid))
                    if r.status_code == 200:
                        out[cid] = r.text
                except Exception as e:  # network hiccup: skip this channel this round
                    log.debug("rss %s failed: %s", cid, e)

        await asyncio.gather(*(one(c) for c in channel_ids))
    return out


def rss_refresh(db: Session, progress: Progress | None = None) -> list[str]:
    """Returns ids of videos that are new and inside the window."""
    channels = list(db.scalars(select(Channel).where(Channel.is_subscribed.is_(True))))
    feeds = asyncio.run(_fetch_feeds([c.id for c in channels]))
    start = window_start(db)
    new_ids: list[str] = []
    for i, ch in enumerate(channels):
        try:
            entries = parse_rss(feeds[ch.id]) if ch.id in feeds else []
        except Exception:
            entries = []
        if entries:
            latest = max(e.published_at for e in entries)
            if ch.last_upload_at is None or latest > ch.last_upload_at:
                ch.last_upload_at = latest
        for e in entries:
            if e.published_at >= start and db.get(Video, e.video_id) is None:
                _insert_from_rss(db, ch.id, e)
                new_ids.append(e.video_id)
        if progress and i % 25 == 0:
            progress(i, len(channels), "Checking RSS feeds")
    db.commit()
    return new_ids


def _insert_from_rss(db: Session, channel_id: str, e: RssEntry) -> None:
    db.add(
        Video(
            id=e.video_id,
            channel_id=channel_id,
            title=e.title,
            description=e.description,
            published_at=e.published_at,
            view_count=e.views,
            format="video",
            format_source="rss",
        )
    )


# --- stats ----------------------------------------------------------------------------


def stale_video_ids(db: Session) -> list[str]:
    now = utcnow()
    fresh_cut, old_cut = now - timedelta(hours=1), now - timedelta(hours=24)
    rows = db.execute(
        select(Video.id, Video.published_at, Video.stats_updated_at).where(
            Video.published_at >= window_start(db)
        )
    )
    out = []
    for vid, published, updated in rows:
        young = published >= now - timedelta(hours=48)  # views move most in the first 48 h
        if updated is None or updated < (fresh_cut if young else old_cut):
            out.append(vid)
    return out


def update_channel_aggregates(db: Session) -> None:
    start = window_start(db)
    days = max(1, (utcnow() - start).days)
    for ch in db.scalars(select(Channel)):
        rows = db.execute(
            select(Video.view_count, Video.format).where(
                Video.channel_id == ch.id, Video.published_at >= start
            )
        ).all()
        ch.uploads_per_month = round(len(rows) * 30 / days, 1)
        views = [v for v, f in rows if v is not None and f == "video"]
        ch.baseline_views_median = statistics.median(views) if views else None
    db.commit()


# --- prune (30-day data policy, plan §4.5) --------------------------------------------


def prune(db: Session) -> int:
    from app.videos.state import UserVideoState

    cutoff = window_start(db)
    saved = select(UserVideoState.video_id).where(UserVideoState.saved_at.is_not(None))
    result = db.execute(delete(Video).where(Video.published_at < cutoff, Video.id.not_in(saved)))
    db.commit()
    return int(getattr(result, "rowcount", 0) or 0)


def refresh_saved_metadata(db: Session, yt: YouTubeClient) -> int:
    """Saved videos outlive the window, so their YouTube data is re-fetched before 30 days."""
    from app.videos.state import UserVideoState

    cutoff = utcnow() - timedelta(days=25)
    ids = list(
        db.scalars(
            select(Video.id)
            .join(UserVideoState, UserVideoState.video_id == Video.id)
            .where(
                UserVideoState.saved_at.is_not(None),
                Video.published_at < window_start(db),
                func.coalesce(Video.stats_updated_at, Video.created_at) < cutoff,
            )
        )
    )
    return enrich(db, yt, ids, check_shorts=False)


# --- full sync --------------------------------------------------------------------------


def full_sync(db: Session, *, manual: bool, progress: Progress) -> str:
    notes: list[str] = []
    if signed_in(db):
        with YouTubeClient(db, manual=manual) as yt:
            last = get_state(db, "subscriptions_synced_at")
            if not last or utcnow() - datetime.fromisoformat(last) > timedelta(hours=24):
                progress(0, 1, "Importing subscriptions")
                res = importer.import_from_api(db, yt)
                set_state(db, "subscriptions_synced_at", utcnow().isoformat())
                notes.append(f"{res.total} subscriptions")
            todo = list(
                db.scalars(
                    select(Channel).where(
                        Channel.is_subscribed.is_(True), Channel.last_synced_at.is_(None)
                    )
                )
            )
            if todo:
                # Estimate first and refuse to start past a limit (plan §6a).
                quota.check(db, len(todo) * 2, manual=manual)
            new_ids: list[str] = []
            for i, ch in enumerate(todo):
                progress(i, len(todo), f"First import: {ch.title}")
                new_ids += backfill_channel(db, yt, ch)
            progress(0, 1, "Checking RSS feeds")
            new_ids += rss_refresh(db)
            progress(0, 1, f"Fetching details for {len(new_ids)} videos")
            enrich(db, yt, list(dict.fromkeys(new_ids)))
            stale = stale_video_ids(db)
            quota.check(db, len(stale) // 50 + 1, manual=manual)
            progress(0, 1, f"Refreshing stats for {len(stale)} videos")
            enrich(db, yt, stale, check_shorts=False)
            refresh_saved_metadata(db, yt)
            notes.append(f"{len(new_ids)} new videos")
    else:
        new = rss_refresh(db, progress)
        notes.append(f"{len(new)} new videos from RSS (sign in for durations and Shorts)")
    update_channel_aggregates(db)
    set_state(db, "last_sync_at", utcnow().isoformat())
    return ", ".join(notes)
