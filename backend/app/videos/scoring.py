"""Relevance 0–100 from the user's own history, no AI calls (plan §7):

0.6 channel_affinity + 0.3 tag_affinity + 0.1 freshness − penalties
"""

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.channels.models import Channel
from app.db import Base, utcnow
from app.tags.models import Tag
from app.tags.service import channel_tag_map
from app.videos.models import Video
from app.videos.state import UserVideoState
from app.watch.models import WatchEvent

W_CHANNEL, W_TAG, W_FRESH = 0.6, 0.3, 0.1
DECAY_DAYS = 60
SATURATION = 3.0
PENALTY = 0.3


class InterestWeight(Base):
    """Learned interest per tag (cached for display) and the user's explicit star / less."""

    __tablename__ = "interest_weights"
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)
    weight: Mapped[float] = mapped_column(Float, default=0)
    explicit_weight: Mapped[float | None] = mapped_column(Float)  # +1 star, −1 "less of this"
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class PickFeedback(Base):
    """'Good pick?' answers on top-ranked videos, for precision@10 (plan §7)."""

    __tablename__ = "pick_feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[str] = mapped_column(String(11))
    rank: Mapped[int] = mapped_column(Integer)
    good: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


@dataclass
class Model:
    channel_raw: dict[str, float]
    channel_aff: dict[str, float]
    tag_aff: dict[int, float]
    top_tags: list[int]
    explicit: dict[int, float]
    tag_names: dict[int, str]
    watched_in_window: dict[str, tuple[int, int]] = field(default_factory=dict)


def build_model(db: Session) -> Model:
    now = utcnow()
    raw: dict[str, float] = defaultdict(float)
    since = now - timedelta(days=365)
    for cid, at in db.execute(
        select(WatchEvent.channel_id, WatchEvent.occurred_at).where(
            WatchEvent.kind.in_(["opened", "watched"]),
            WatchEvent.occurred_at >= since,
            WatchEvent.channel_id.is_not(None),
        )
    ):
        raw[str(cid)] += math.exp(-(now - at).total_seconds() / 86400 / DECAY_DAYS)
    # Saving counts more than watching; hiding counts against.
    for cid, saved, hidden in db.execute(
        select(
            Video.channel_id,
            func.count(UserVideoState.saved_at),
            func.count(UserVideoState.hidden_at),
        )
        .join(UserVideoState, UserVideoState.video_id == Video.id)
        .group_by(Video.channel_id)
    ):
        raw[cid] += 1.0 * saved - 1.0 * hidden
    ch_aff = {c: 1 - math.exp(-max(0.0, r) / SATURATION) for c, r in raw.items()}

    tags_of = channel_tag_map(db)
    tag_raw: dict[int, float] = defaultdict(float)
    for cid, r in raw.items():
        for t in tags_of.get(cid, ()):
            tag_raw[t] += max(0.0, r)
    top = max(tag_raw.values(), default=0.0)
    explicit = {
        iw.tag_id: iw.explicit_weight
        for iw in db.scalars(
            select(InterestWeight).where(InterestWeight.explicit_weight.is_not(None))
        )
        if iw.explicit_weight is not None
    }
    tag_aff = {t: (v / top if top else 0.0) for t, v in tag_raw.items()}
    for t, e in explicit.items():
        if e > 0:  # a star is a floor, so cold start still ranks starred topics first
            tag_aff[t] = max(tag_aff.get(t, 0.0), 0.8)
    top_tags = [t for t, v in sorted(tag_raw.items(), key=lambda kv: -kv[1])[:3] if v > 0]

    window: dict[str, tuple[int, int]] = {}
    for cid, total, watched in db.execute(
        select(Video.channel_id, func.count(), func.count(UserVideoState.watched_at))
        .outerjoin(UserVideoState, UserVideoState.video_id == Video.id)
        .group_by(Video.channel_id)
    ):
        window[cid] = (int(watched), int(total))
    names = {t.id: t.name for t in db.scalars(select(Tag))}
    return Model(raw, ch_aff, tag_aff, top_tags, explicit, names, window)


def score(m: Model, video: Video, channel: Channel, tag_ids: set[int]) -> tuple[int, list[str]]:
    now = utcnow()
    ch = m.channel_aff.get(channel.id, 0.0)
    tag = max((m.tag_aff.get(t, 0.0) for t in tag_ids), default=0.0)
    age_h = max(0.0, (now - video.published_at).total_seconds() / 3600)
    fresh = math.exp(-age_h / 72)
    penalty = PENALTY if channel.less_of_this else 0.0
    if any(m.explicit.get(t, 0) < 0 for t in tag_ids):
        penalty += PENALTY
    value = W_CHANNEL * ch + W_TAG * tag + W_FRESH * fresh - penalty
    reasons: list[str] = []
    watched, total = m.watched_in_window.get(channel.id, (0, 0))
    if watched:
        reasons.append(f"You watched {watched} of this channel's last {total} videos")
    elif ch >= 0.5:
        reasons.append(f"You often watch {channel.title}")
    for t in tag_ids:
        if m.explicit.get(t, 0) > 0:
            reasons.append(f"You starred {m.tag_names.get(t, 'a tag')}")
        elif t in m.top_tags:
            reasons.append(f"{m.tag_names.get(t, 'A tag')} is one of your top tags")
    if age_h < 24:
        reasons.append("New upload")
    if penalty:
        reasons.append("Ranked lower: you asked for less of this")
    return round(100 * min(1.0, max(0.0, value))), reasons[:4]


def refresh_interest_weights(db: Session) -> None:
    m = build_model(db)
    rows = {iw.tag_id: iw for iw in db.scalars(select(InterestWeight))}
    for t in m.tag_names:
        iw = rows.get(t) or InterestWeight(tag_id=t)
        iw.weight, iw.updated_at = round(m.tag_aff.get(t, 0.0), 3), utcnow()
        db.add(iw)
    db.commit()


def enrich(db: Session, rows: list, f: object) -> list:  # type: ignore[type-arg]
    m = build_model(db)
    for r in rows:
        r.score, r.reasons = score(m, r.video, r.channel, r.tag_ids)
    return rows
