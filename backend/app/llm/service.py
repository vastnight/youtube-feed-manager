"""Provider selection, budget guard, usage log and circuit breaker (plan §6, §6a)."""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.llm.models import LLMUsage
from app.llm.provider import (
    AIUnavailable,
    LLMProvider,
    PermanentLLMError,
    RetryableLLMError,
    Usage,
)
from app.security.secrets import get_secret_store
from app.settings.service import AppSettings, get_app_settings
from app.state import get_state, set_state

API_KEY = "anthropic_api_key"
BREAKER_FAILURES = 3
BREAKER_PAUSE = timedelta(hours=1)

_override: LLMProvider | None = None  # tests


def set_provider_override(p: LLMProvider | None) -> None:
    global _override
    _override = p


def api_key_set() -> bool:
    import os

    return bool(get_secret_store().get(API_KEY) or os.environ.get("ANTHROPIC_API_KEY"))


def served_locally(p: LLMProvider | None) -> bool:
    """True when the provider (or a fallback wrapper's current mode) runs a local model: free,
    outside the budget, and its errors do not trip the API's circuit breaker."""
    return bool(getattr(p, "is_local", False))


def local_provider(s: AppSettings) -> LLMProvider:
    from app.config import get_settings
    from app.llm.ollama_adapter import OllamaProvider

    cfg = get_settings()
    return OllamaProvider(s.local_model, base_url=cfg.ollama_url, num_ctx=cfg.ollama_num_ctx)


def get_provider(db: Session) -> LLMProvider:
    s = get_app_settings(db)
    if not s.ai_enabled or s.ai_provider == "none":
        raise AIUnavailable("AI is turned off in Settings.")
    if s.ai_provider == "ollama":
        return local_provider(s)
    st = status(db)
    if st["state"] == "paused":
        if s.local_fallback:
            return local_provider(s)
        raise AIUnavailable(st["message"])
    if _override is not None:
        primary = _override
    else:
        from app.llm.anthropic_adapter import AnthropicProvider

        try:  # without a key the SDK reads ANTHROPIC_API_KEY / ant login
            primary = AnthropicProvider(get_secret_store().get(API_KEY))
        except Exception as e:
            if s.local_fallback:
                return local_provider(s)
            raise AIUnavailable(f"Could not start the AI client ({e}).") from e
    if not s.local_fallback:
        return primary
    from app.llm.ollama_adapter import FallbackProvider

    return FallbackProvider(primary, local_provider(s), lambda e: on_failure(db, e))


# --- cost -----------------------------------------------------------------------------


def cost(s: AppSettings, input_tokens: int, output_tokens: int) -> float:
    return (input_tokens * s.price_input_per_mtok + output_tokens * s.price_output_per_mtok) / 1e6


def spent_since(db: Session, since: datetime) -> float:
    total = db.scalar(
        select(func.coalesce(func.sum(LLMUsage.est_cost), 0.0)).where(
            LLMUsage.created_at >= since, LLMUsage.status != "dry_run"
        )
    )
    return float(total or 0)


def _day_start() -> datetime:
    now = utcnow().astimezone()
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _month_start() -> datetime:
    return _day_start().replace(day=1)


def check_budget(db: Session, est_cost: float, provider: LLMProvider | None = None) -> None:
    """Refuse a request that would cross the daily or monthly budget. Server-side, so even a
    bug or a CSRF attempt stops at the cap. A local model is free; with the local fallback on,
    a request over budget goes to the local model instead."""
    if served_locally(provider):
        return
    s = get_app_settings(db)
    msg = None
    if spent_since(db, _day_start()) + est_cost > s.daily_budget:
        msg = "AI paused: daily budget reached."
    elif spent_since(db, _month_start()) + est_cost > s.monthly_budget:
        msg = "AI paused: monthly budget reached."
    if msg is None:
        return
    force_local = getattr(provider, "force_local", None)
    if callable(force_local):
        force_local()
        return
    raise AIUnavailable(msg)


def served_by(db: Session, provider: LLMProvider | None, model: str) -> tuple[str, str]:
    """(provider name, model) that actually answered, for logs and classification records."""
    if served_locally(provider):
        return "ollama", get_app_settings(db).local_model
    return get_app_settings(db).ai_provider, model


def record(
    db: Session,
    *,
    purpose: str,
    model: str,
    usage: Usage,
    items: int,
    status: str = "ok",
    provider: LLMProvider | None = None,
) -> None:
    s = get_app_settings(db)
    name, model = served_by(db, provider, model)
    db.add(
        LLMUsage(
            provider=name,
            model=model,
            purpose=purpose,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            est_cost=0.0 if name == "ollama" else cost(s, usage.input_tokens, usage.output_tokens),
            item_count=items,
            status=status,
        )
    )
    db.commit()


# --- circuit breaker ------------------------------------------------------------------


def status(db: Session) -> dict[str, Any]:
    st: dict[str, Any] = get_state(db, "ai_status", {}) or {}
    if (
        st.get("state") == "paused"
        and st.get("until")
        and datetime.fromisoformat(st["until"]) <= utcnow()
    ):
        st = {"state": "ok", "failures": 0}
        set_state(db, "ai_status", st)
    return {
        "state": st.get("state", "ok"),
        "message": st.get("message", ""),
        "kind": st.get("kind"),
        "until": st.get("until"),
        "failures": st.get("failures", 0),
    }


def on_success(db: Session, provider: LLMProvider | None = None) -> None:
    if served_locally(provider):
        return  # the API's state is unchanged by a local answer
    if (get_state(db, "ai_status", {}) or {}).get("failures"):
        set_state(db, "ai_status", {"state": "ok", "failures": 0})


def on_failure(db: Session, e: Exception, provider: LLMProvider | None = None) -> None:
    if served_locally(provider):
        return  # a local model error says nothing about the API
    st = status(db)
    if isinstance(e, PermanentLLMError):
        set_state(
            db,
            "ai_status",
            {
                "state": "paused",
                "kind": "permanent",
                "message": f"AI tagging paused: {e}. Update it in Settings.",
                "failures": 0,
            },
        )
    elif isinstance(e, RetryableLLMError):
        failures = int(st["failures"]) + 1
        if failures >= BREAKER_FAILURES:
            set_state(
                db,
                "ai_status",
                {
                    "state": "paused",
                    "kind": "retryable",
                    "failures": failures,
                    "message": f"AI paused for an hour after repeated errors ({e}).",
                    "until": (utcnow() + BREAKER_PAUSE).isoformat(),
                },
            )
        else:
            set_state(
                db,
                "ai_status",
                {"state": "ok", "failures": failures, "message": f"Last AI error: {e}"},
            )


def resume(db: Session) -> None:
    set_state(db, "ai_status", {"state": "ok", "failures": 0})


def usage_summary(db: Session) -> dict[str, Any]:
    s = get_app_settings(db)
    rows = db.execute(
        select(
            LLMUsage.purpose,
            func.sum(LLMUsage.input_tokens),
            func.sum(LLMUsage.output_tokens),
            func.sum(LLMUsage.est_cost),
        )
        .where(LLMUsage.created_at >= _month_start(), LLMUsage.status != "dry_run")
        .group_by(LLMUsage.purpose)
    )
    return {
        "today_cost": round(spent_since(db, _day_start()), 4),
        "month_cost": round(spent_since(db, _month_start()), 4),
        "daily_budget": s.daily_budget,
        "monthly_budget": s.monthly_budget,
        "currency": s.currency,
        "by_purpose": [
            {
                "purpose": p,
                "input_tokens": int(i or 0),
                "output_tokens": int(o or 0),
                "cost": round(float(c or 0), 4),
            }
            for p, i, o, c in rows
        ],
        "status": status(db),
        "enabled": s.ai_enabled,
        "key_set": api_key_set(),
    }
