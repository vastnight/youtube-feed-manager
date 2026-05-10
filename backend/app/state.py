"""Small key/value tables: `app_state` (app-owned) and `user_prefs` (UI preferences)."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.db import Base, utcnow


class AppState(Base):
    __tablename__ = "app_state"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class UserPref(Base):
    __tablename__ = "user_prefs"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)


def get_state(db: Session, key: str, default: Any = None) -> Any:
    row = db.get(AppState, key)
    return default if row is None else row.value


def set_state(db: Session, key: str, value: Any, *, commit: bool = True) -> None:
    row = db.get(AppState, key)
    if row is None:
        db.add(AppState(key=key, value=value))
    else:
        row.value = value
        row.updated_at = utcnow()
    if commit:
        db.commit()
