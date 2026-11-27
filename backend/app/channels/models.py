from datetime import datetime

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class Channel(Base):
    __tablename__ = "channels"

    id: Mapped[str] = mapped_column(String(24), primary_key=True)  # YouTube channel id
    title: Mapped[str] = mapped_column(String(200), default="")
    handle: Mapped[str | None] = mapped_column(String(100))
    thumbnail_url: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text, default="")
    subscriber_count: Mapped[int | None] = mapped_column(Integer)
    subscriber_count_hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    uploads_playlist_id: Mapped[str | None] = mapped_column(String(40))
    last_synced_at: Mapped[datetime | None]
    last_upload_at: Mapped[datetime | None]
    uploads_per_month: Mapped[float | None] = mapped_column(Float)
    baseline_views_median: Mapped[float | None] = mapped_column(Float)
    is_subscribed: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    # User controls: rank lower, and "always the channel's tags" (skip video-level AI).
    less_of_this: Mapped[bool] = mapped_column(Boolean, default=False)
    skip_video_ai: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_tagged_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
