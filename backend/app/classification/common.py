"""Shared pieces of the AI pipelines: batching with estimate → budget → call → record."""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm import service as llm
from app.llm.provider import AIUnavailable, LLMError, LLMProvider, RetryableLLMError, Usage
from app.settings.service import get_app_settings
from app.tags.models import Tag

T = TypeVar("T")
M = TypeVar("M", bound=BaseModel)
BATCH = 20
CHARS_PER_TOKEN = 3.5


@dataclass
class Estimate:
    items: int
    input_tokens: int
    output_tokens: int
    cost: float
    currency: str


def tag_names(db: Session) -> dict[str, int]:
    return {t.name.lower(): t.id for t in db.scalars(select(Tag))}


def tag_list_text(db: Session) -> str:
    return "\n".join(sorted(t.name for t in db.scalars(select(Tag))))


def estimate(db: Session, system: str, payloads: Sequence[str], out_per_item: int) -> Estimate:
    s = get_app_settings(db)
    batches = max(1, -(-len(payloads) // BATCH))
    inp = int((len(system) * batches + sum(len(p) for p in payloads)) / CHARS_PER_TOKEN)
    out = out_per_item * len(payloads) + 200 * batches  # + a little thinking at low effort
    return Estimate(len(payloads), inp, out, round(llm.cost(s, inp, out), 4), s.currency)


def run_batches[T, M: BaseModel](
    db: Session,
    *,
    provider: LLMProvider,
    items: Sequence[T],
    purpose: str,
    model: str,
    system: str,
    render: Callable[[Sequence[T]], str],
    schema: dict[str, Any],
    result_model: type[M],
    out_per_item: int,
    apply: Callable[[Sequence[T], M], None],
    progress: Callable[[int, int, str], None],
) -> tuple[int, str | None]:
    """Returns (items done, reason it stopped early or None)."""
    s = get_app_settings(db)
    done = 0
    for i in range(0, len(items), BATCH):
        batch = items[i : i + BATCH]
        user = render(batch)
        progress(i, len(items), f"AI tagging ({purpose.replace('_', ' ')})")
        in_tokens = provider.count_tokens(model=model, system=system, user=user)
        out_tokens = out_per_item * len(batch) + 200
        try:
            llm.check_budget(db, llm.cost(s, in_tokens, out_tokens), provider)
        except AIUnavailable as e:
            return done, str(e)
        if s.dry_run:
            llm.record(
                db,
                purpose=purpose,
                model=model,
                usage=Usage(in_tokens, out_tokens),
                items=len(batch),
                status="dry_run",
                provider=provider,
            )
            done += len(batch)
            continue
        parsed: M | None = None
        for attempt in range(2):  # one retry on a validation failure (plan §6)
            try:
                res = provider.structured(
                    model=model,
                    system=system,
                    user=user,
                    schema=schema,
                    max_tokens=out_tokens + 4000,
                )
            except LLMError as e:
                llm.on_failure(db, e, provider)
                return done, str(e)
            llm.record(
                db,
                purpose=purpose,
                model=model,
                usage=res.usage,
                items=len(batch),
                provider=provider,
            )
            try:
                parsed = result_model.model_validate(res.data)
                break
            except ValidationError:
                if attempt == 1:
                    llm.on_failure(db, RetryableLLMError("output failed validation"), provider)
        if parsed is None:
            continue
        llm.on_success(db, provider)
        apply(batch, parsed)
        done += len(batch)
    return done, None


def as_data(obj: Any) -> str:
    """Creator-written text goes in as JSON data, never as instructions (plan §9a)."""
    return json.dumps(obj, ensure_ascii=False)
