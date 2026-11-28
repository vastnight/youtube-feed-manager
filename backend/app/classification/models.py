from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class Classification(Base):
    """The cache: one row per video per (input_hash, model, prompt_version, taxonomy_hash)."""

    __tablename__ = "classifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[str] = mapped_column(String(11), index=True)
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(64))
    prompt_version: Mapped[str] = mapped_column(String(10))
    taxonomy_hash: Mapped[str] = mapped_column(String(16))
    input_hash: Mapped[str] = mapped_column(String(16), index=True)
    used_transcript: Mapped[bool] = mapped_column(Boolean, default=False)
    raw_output: Mapped[Any] = mapped_column(JSON)
    confidence: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class VideoMood(Base):
    __tablename__ = "video_mood"
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True
    )
    mood: Mapped[str] = mapped_column(String(8))  # light | neutral | heavy
    confidence: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(8), default="ai")  # ai | manual
    classification_id: Mapped[int | None]
