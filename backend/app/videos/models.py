from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[str] = mapped_column(String(11), primary_key=True)
    channel_id: Mapped[str] = mapped_column(
        ForeignKey("channels.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[datetime] = mapped_column(index=True)
    duration_s: Mapped[int | None] = mapped_column(Integer)
    # video | short | live | premiere, and how it was decided (plan §4.3)
    format: Mapped[str] = mapped_column(String(10), default="video", index=True)
    format_source: Mapped[str] = mapped_column(String(20), default="unknown")
    view_count: Mapped[int | None] = mapped_column(Integer)
    like_count: Mapped[int | None] = mapped_column(Integer)
    comment_count: Mapped[int | None] = mapped_column(Integer)
    yt_category_id: Mapped[str | None] = mapped_column(String(10))
    yt_tags: Mapped[Any] = mapped_column(JSON, default=list)
    default_language: Mapped[str | None] = mapped_column(String(20))
    stats_updated_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
