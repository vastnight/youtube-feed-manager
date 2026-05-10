from datetime import date, datetime

from sqlalchemy import Date, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow


class QuotaUsage(Base):
    """One row per API call batch, keyed by the Pacific-time day YouTube resets on."""

    __tablename__ = "quota_usage"
    id: Mapped[int] = mapped_column(primary_key=True)
    date_pt: Mapped[date] = mapped_column(Date, index=True)
    operation: Mapped[str] = mapped_column(String(40))
    units: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
