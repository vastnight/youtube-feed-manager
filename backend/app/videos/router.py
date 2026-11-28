from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.db import get_db
from app.settings.service import get_app_settings
from app.tags import service as tags
from app.videos import service
from app.videos.models import Video
from app.watch import service as watch
from app.youtube.ids import is_channel_id, is_video_id

router = APIRouter(prefix="/api/videos", tags=["videos"])


class VideoOut(BaseModel):
    id: str
    channel_id: str
    channel_title: str
    title: str
    published_at: datetime
    duration_s: int | None
    format: str
    view_count: int | None
    tag_ids: list[int]
    watched: bool
    saved: bool
    hidden: bool
    score: int | None
    reasons: list[str]
    mood: str | None
    missed_channel: bool
    classified: bool


class VideoPage(BaseModel):
    items: list[VideoOut]
    next_cursor: str | None
    total: int
    has_scores: bool
    has_mood: bool


class Filters(BaseModel):
    format: service.Format = "video"
    channel_ids: list[str] = []
    tag_ids: list[int] = []
    published_after: datetime | None = None
    published_before: datetime | None = None
    state: service.StateFilter = "any"
    mood: str | None = None
    q: str = Field("", max_length=200)
    sort: service.SortKey = "newest"

    @field_validator("channel_ids")
    @classmethod
    def _cids(cls, v: list[str]) -> list[str]:
        if not all(is_channel_id(c) for c in v):
            raise ValueError("invalid channel id")
        return v


def _ids(v: list[str]) -> list[str]:
    if not v or len(v) > 500 or not all(is_video_id(i) for i in v):
        raise HTTPException(422, "Give 1–500 valid video ids.")
    return list(dict.fromkeys(v))


def out(r: service.Row) -> VideoOut:
    v, st = r.video, r.state
    return VideoOut(
        id=v.id,
        channel_id=v.channel_id,
        channel_title=r.channel.title,
        title=v.title,
        published_at=v.published_at,
        duration_s=v.duration_s,
        format=v.format,
        view_count=v.view_count,
        tag_ids=sorted(r.tag_ids),
        watched=bool(st and st.watched_at),
        saved=bool(st and st.saved_at),
        hidden=bool(st and st.hidden_at),
        score=r.score,
        reasons=r.reasons,
        mood=r.mood,
        missed_channel=r.missed_channel,
        classified=r.classified,
    )


@router.get("")
def list_videos(
    format: service.Format = "video",
    channel_ids: list[str] = Query(default=[]),
    tag_ids: list[int] = Query(default=[]),
    published_after: datetime | None = None,
    published_before: datetime | None = None,
    state: service.StateFilter = "any",
    mood: str | None = None,
    q: str = Query("", max_length=200),
    sort: service.SortKey = "newest",
    cursor: str | None = None,
    limit: int = Query(48, ge=1, le=200),
    db: Session = Depends(get_db),
) -> VideoPage:
    f = Filters(
        format=format,
        channel_ids=channel_ids,
        tag_ids=tag_ids,
        published_after=published_after,
        published_before=published_before,
        state=state,
        mood=mood,
        q=q,
        sort=sort,
    )
    rows = service.query_rows(db, service.VideoQuery(**f.model_dump()))
    items, nxt = service.page(rows, sort, cursor, limit)
    return VideoPage(
        items=[out(r) for r in items],
        next_cursor=nxt,
        total=len(rows),
        has_scores=any(r.score is not None for r in rows),
        has_mood=any(r.mood for r in rows),
    )


class StatePatch(BaseModel):
    watched: bool | None = None
    saved: bool | None = None
    hidden: bool | None = None


class BulkState(StatePatch):
    ids: list[str] = []
    # "Mark all as watched" for everything matching the current filters.
    filters: Filters | None = None


class OpenedIn(BaseModel):
    ids: list[str]


class OpenedOut(BaseModel):
    undo_token: str
    count: int


class UndoIn(BaseModel):
    undo_token: str


class TagIds(BaseModel):
    tag_ids: list[int]


@router.patch("/{video_id}/state")
def patch_state(video_id: str, body: StatePatch, db: Session = Depends(get_db)) -> StatePatch:
    _ids([video_id])
    watch.set_state(db, [video_id], **body.model_dump())
    return body


@router.post("/state")
def bulk_state(body: BulkState, db: Session = Depends(get_db)) -> dict[str, int]:
    if body.filters is not None:
        rows = service.query_rows(db, service.VideoQuery(**body.filters.model_dump()))
        ids = [r.video.id for r in rows]
    else:
        ids = _ids(body.ids)
    watch.set_state(db, ids, watched=body.watched, saved=body.saved, hidden=body.hidden)
    return {"count": len(ids)}


@router.post("/opened")
def opened(body: OpenedIn, db: Session = Depends(get_db)) -> OpenedOut:
    ids = _ids(body.ids)
    return OpenedOut(undo_token=watch.record_opened(db, ids), count=len(ids))


@router.post("/opened/undo")
def undo_opened(body: UndoIn, db: Session = Depends(get_db)) -> dict[str, int]:
    return {"count": watch.undo_opened(db, body.undo_token)}


class MoodIn(BaseModel):
    mood: Literal["light", "neutral", "heavy"] | None


@router.put("/{video_id}/mood")
def put_mood(video_id: str, body: MoodIn, db: Session = Depends(get_db)) -> MoodIn:
    """Manual corrections win over AI (source='manual'); null clears the label."""
    from app.classification.models import VideoMood

    v = db.get(Video, _ids([video_id])[0])
    if v is None:
        raise HTTPException(404, "Video not found")
    vm = db.get(VideoMood, v.id)
    if body.mood is None:
        if vm is not None:
            db.delete(vm)
    elif vm is None:
        db.add(VideoMood(video_id=v.id, mood=body.mood, confidence=1.0, source="manual"))
    else:
        vm.mood, vm.source, vm.confidence = body.mood, "manual", 1.0
    db.commit()
    return body


@router.put("/{video_id}/tags")
def put_video_tags(video_id: str, body: TagIds, db: Session = Depends(get_db)) -> TagIds:
    v = db.get(Video, _ids([video_id])[0])
    if v is None:
        raise HTTPException(404, "Video not found")
    threshold = get_app_settings(db).tag_confidence_threshold
    tags.set_video_tags(db, v.id, v.channel_id, set(body.tag_ids), threshold)
    return TagIds(
        tag_ids=sorted(tags.resolve_video_tags(db, [(v.id, v.channel_id)], threshold)[v.id])
    )
