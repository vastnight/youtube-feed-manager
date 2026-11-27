"""Watched state lives in the app (plan §4.6). Opening a video counts as watched."""

import secrets
import threading
import time
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.videos.models import Video
from app.videos.state import UserVideoState
from app.watch.models import WatchEvent

UNDO_TTL_S = 600
_undo: dict[str, tuple[float, list[tuple[str, datetime | None]]]] = {}
_lock = threading.Lock()


def state_for(db: Session, video_id: str) -> UserVideoState:
    st = db.get(UserVideoState, video_id)
    if st is None:
        st = UserVideoState(video_id=video_id)
        db.add(st)
    return st


def _channels(db: Session, ids: list[str]) -> dict[str, str]:
    return dict(db.execute(select(Video.id, Video.channel_id).where(Video.id.in_(ids))).all())


def record_opened(db: Session, ids: list[str]) -> str:
    now, chans, previous = utcnow(), _channels(db, ids), []
    for vid in ids:
        st = state_for(db, vid)
        previous.append((vid, st.watched_at))
        st.watched_at = st.watched_at or now
        db.add(
            WatchEvent(
                video_id=vid,
                channel_id=chans.get(vid),
                kind="opened",
                source="app",
                occurred_at=now,
            )
        )
    db.commit()
    token = secrets.token_urlsafe(12)
    with _lock:
        for k in [k for k, (t, _) in _undo.items() if time.monotonic() - t > UNDO_TTL_S]:
            del _undo[k]
        _undo[token] = (time.monotonic(), previous)
    return token


def undo_opened(db: Session, token: str) -> int:
    with _lock:
        entry = _undo.pop(token, None)
    if entry is None:
        return 0
    chans = _channels(db, [v for v, _ in entry[1]])
    for vid, prev in entry[1]:
        state_for(db, vid).watched_at = prev
        if prev is None:
            db.add(
                WatchEvent(
                    video_id=vid,
                    channel_id=chans.get(vid),
                    kind="unwatched",
                    source="app",
                    occurred_at=utcnow(),
                )
            )
    db.commit()
    return len(entry[1])


def set_state(
    db: Session,
    ids: list[str],
    *,
    watched: bool | None = None,
    saved: bool | None = None,
    hidden: bool | None = None,
) -> None:
    now, chans = utcnow(), _channels(db, ids)
    for vid in ids:
        st = state_for(db, vid)
        if watched is not None and bool(st.watched_at) != watched:
            st.watched_at = now if watched else None
            db.add(
                WatchEvent(
                    video_id=vid,
                    channel_id=chans.get(vid),
                    kind="watched" if watched else "unwatched",
                    source="manual",
                    occurred_at=now,
                )
            )
        if saved is not None:
            st.saved_at = (st.saved_at or now) if saved else None
        if hidden is not None:
            st.hidden_at = (st.hidden_at or now) if hidden else None
    db.commit()
