from datetime import datetime

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class UserVideoState(Base):
    """User state per video. No FK to videos: rows survive pruning (saved videos are kept)."""

    __tablename__ = "user_video_state"
    video_id: Mapped[str] = mapped_column(String(11), primary_key=True)
    watched_at: Mapped[datetime | None]
    saved_at: Mapped[datetime | None]
    hidden_at: Mapped[datetime | None]
    rating: Mapped[int | None] = mapped_column(Integer)
