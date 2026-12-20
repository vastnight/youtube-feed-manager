"""User-editable settings, stored as one JSON document in `app_state`."""

from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.state import get_state, set_state


class AppSettings(BaseModel):
    # Sync
    window_days: int = Field(30, ge=1, le=30)
    quota_soft_limit: int = Field(5000, ge=100, le=10000)
    quota_hard_limit: int = Field(9000, ge=100, le=10000)

    # AI (plan §6, §6a)
    ai_enabled: bool = False
    # "ollama": a local model only. local_fallback: use it when the API is paused (errors,
    # bad key), over budget or unreachable.
    ai_provider: Literal["anthropic", "ollama", "none"] = "anthropic"
    local_fallback: bool = False
    local_model: str = "qwen3:4b"
    tagging_model: str = "claude-haiku-5-5"
    chat_model: str = "claude-haiku-5-5"
    currency: str = "€"
    price_input_per_mtok: float = Field(0.10, ge=0)
    price_output_per_mtok: float = Field(0.50, ge=0)
    daily_budget: float = Field(0.20, ge=0)
    monthly_budget: float = Field(3.0, ge=0)
    dry_run: bool = False
    classify_shorts: bool = False
    video_ai_enabled: bool = False
    auto_classify_after_sync: bool = True
    tag_confidence_threshold: float = Field(0.6, ge=0, le=1)
    mood_confidence_threshold: float = Field(0.7, ge=0, le=1)

    # UI
    reduce_motion: bool = False


class AppSettingsPatch(BaseModel):
    model_config = {"extra": "forbid"}

    window_days: int | None = Field(None, ge=1, le=30)
    quota_soft_limit: int | None = Field(None, ge=100, le=10000)
    quota_hard_limit: int | None = Field(None, ge=100, le=10000)
    ai_enabled: bool | None = None
    ai_provider: Literal["anthropic", "ollama", "none"] | None = None
    local_fallback: bool | None = None
    local_model: str | None = Field(
        None, pattern=r"^[a-z0-9._\-]+(:[a-z0-9._\-]+)?$", max_length=64
    )
    tagging_model: str | None = Field(None, pattern=r"^[a-z0-9.\-]{3,64}$")
    chat_model: str | None = Field(None, pattern=r"^[a-z0-9.\-]{3,64}$")
    currency: str | None = Field(None, max_length=4)
    price_input_per_mtok: float | None = Field(None, ge=0)
    price_output_per_mtok: float | None = Field(None, ge=0)
    daily_budget: float | None = Field(None, ge=0)
    monthly_budget: float | None = Field(None, ge=0)
    dry_run: bool | None = None
    classify_shorts: bool | None = None
    video_ai_enabled: bool | None = None
    auto_classify_after_sync: bool | None = None
    tag_confidence_threshold: float | None = Field(None, ge=0, le=1)
    mood_confidence_threshold: float | None = Field(None, ge=0, le=1)
    reduce_motion: bool | None = None


def get_app_settings(db: Session) -> AppSettings:
    return AppSettings.model_validate(get_state(db, "settings", {}) or {})


def update_app_settings(db: Session, patch: AppSettingsPatch) -> AppSettings:
    current = get_app_settings(db)
    merged = current.model_copy(update=patch.model_dump(exclude_none=True))
    merged = AppSettings.model_validate(merged.model_dump())
    if merged.quota_soft_limit > merged.quota_hard_limit:
        raise ValueError("The soft quota limit must not exceed the hard limit.")
    set_state(db, "settings", merged.model_dump())
    return merged
