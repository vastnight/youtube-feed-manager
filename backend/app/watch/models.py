from datetime import datetime

from sqlalchemy import Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class WatchEvent(Base):
    """IDs and times only, no FK to videos: survives pruning (plan §4.6)."""

    __tablename__ = "watch_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[str] = mapped_column(String(11), index=True)
    channel_id: Mapped[str | None] = mapped_column(String(24), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # opened | watched | unwatched
    source: Mapped[str] = mapped_column(String(10))  # app | manual | takeout | extension
    occurred_at: Mapped[datetime] = mapped_column(index=True)

    __table_args__ = (Index("ix_watch_dedupe", "video_id", "occurred_at", "source"),)
