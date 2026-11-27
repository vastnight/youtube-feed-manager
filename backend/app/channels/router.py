from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.channels.models import Channel
from app.db import get_db, utcnow
from app.tags import service as tags
from app.tags.models import Tag
from app.videos.models import Video
from app.videos.state import UserVideoState
from app.watch.models import WatchEvent
from app.youtube.ids import is_channel_id

router = APIRouter(prefix="/api/channels", tags=["channels"])

View = Literal["all", "missed", "quiet", "new"]
Sort = Literal["latest", "az", "last_watched", "unwatched"]
MISSED_AFTER = timedelta(weeks=4)
QUIET_AFTER = timedelta(days=90)
NEW_WITHIN = timedelta(days=7)


class ChannelOut(BaseModel):
    id: str
    title: str
    handle: str | None
    thumbnail_url: str | None
    subscriber_count: int | None
    last_upload_at: datetime | None
    last_watched_at: datetime | None
    watch_count: int
    unwatched_count: int
    new_count: int
    tag_ids: list[int]
    less_of_this: bool
    skip_video_ai: bool
    missed: bool
    quiet: bool


class ChannelPatch(BaseModel):
    less_of_this: bool | None = None
    skip_video_ai: bool | None = None


class TagIds(BaseModel):
    tag_ids: list[int]


def channel_rows(db: Session, ids: list[str] | None = None) -> list[ChannelOut]:
    now = utcnow()
    q = select(Channel).where(Channel.is_subscribed.is_(True))
    if ids is not None:
        q = q.where(Channel.id.in_(ids))
    channels = list(db.scalars(q))
    watched = {
        cid: (last, n)
        for cid, last, n in db.execute(
            select(WatchEvent.channel_id, func.max(WatchEvent.occurred_at), func.count())
            .where(WatchEvent.kind.in_(["opened", "watched"]))
            .group_by(WatchEvent.channel_id)
        )
    }
    unwatched: dict[str, int] = {}
    new: dict[str, int] = {}
    rows = db.execute(
        select(Video.channel_id, Video.published_at)
        .outerjoin(UserVideoState, UserVideoState.video_id == Video.id)
        .where(UserVideoState.watched_at.is_(None), UserVideoState.hidden_at.is_(None))
    )
    for cid, published in rows:
        unwatched[cid] = unwatched.get(cid, 0) + 1
        if published >= now - NEW_WITHIN:
            new[cid] = new.get(cid, 0) + 1
    tag_map = tags.channel_tag_map(db)
    out = []
    for c in channels:
        last_w, n_w = watched.get(c.id, (None, 0))
        un = unwatched.get(c.id, 0)
        out.append(
            ChannelOut(
                id=c.id,
                title=c.title,
                handle=c.handle,
                thumbnail_url=c.thumbnail_url,
                subscriber_count=c.subscriber_count,
                last_upload_at=c.last_upload_at,
                last_watched_at=last_w,
                watch_count=n_w,
                unwatched_count=un,
                new_count=new.get(c.id, 0),
                tag_ids=sorted(tag_map.get(c.id, set())),
                less_of_this=c.less_of_this,
                skip_video_ai=c.skip_video_ai,
                # Used to watch (2+ views), has unwatched uploads, not opened in 4+ weeks.
                missed=bool(n_w >= 2 and un and last_w and now - last_w >= MISSED_AFTER),
                quiet=bool(c.last_upload_at and now - c.last_upload_at >= QUIET_AFTER),
            )
        )
    return out


@router.get("")
def list_channels(
    q: str = "",
    view: View = "all",
    sort: Sort = "latest",
    tag_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[ChannelOut]:
    rows = channel_rows(db)
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r.title.lower() or ql in (r.handle or "").lower()]
    if tag_id is not None:
        rows = [r for r in rows if tag_id in r.tag_ids]
    if view == "missed":
        rows = [r for r in rows if r.missed]
    elif view == "quiet":
        rows = [r for r in rows if r.quiet]
    elif view == "new":
        rows = [r for r in rows if r.new_count]
    epoch = datetime.min.replace(tzinfo=utcnow().tzinfo)
    keys = {
        "latest": lambda r: r.last_upload_at or epoch,
        "last_watched": lambda r: r.last_watched_at or epoch,
        "unwatched": lambda r: r.unwatched_count,
    }
    if sort == "az":
        rows.sort(key=lambda r: r.title.lower())
    else:
        rows.sort(key=keys[sort], reverse=True)
    return rows


def _get(db: Session, channel_id: str) -> Channel:
    ch = db.get(Channel, channel_id) if is_channel_id(channel_id) else None
    if ch is None:
        raise HTTPException(404, "Channel not found")
    return ch


@router.patch("/{channel_id}")
def patch_channel(channel_id: str, body: ChannelPatch, db: Session = Depends(get_db)) -> ChannelOut:
    ch = _get(db, channel_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(ch, k, v)
    db.commit()
    return channel_rows(db, [ch.id])[0]


@router.put("/{channel_id}/tags")
def put_channel_tags(channel_id: str, body: TagIds, db: Session = Depends(get_db)) -> ChannelOut:
    ch = _get(db, channel_id)
    ids = set(body.tag_ids)
    if ids and len(ids) != len(list(db.scalars(select(Tag.id).where(Tag.id.in_(ids))))):
        raise HTTPException(422, "Unknown tag id")
    tags.set_channel_tags(db, ch.id, ids)
    return channel_rows(db, [ch.id])[0]
