from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.llm import service as llm
from app.youtube import quota


class OperationUnits(BaseModel):
    operation: str
    units: int


class YouTubeUsage(BaseModel):
    units_today: int
    soft_limit: int
    hard_limit: int
    by_operation: list[OperationUnits]
    paused_until: datetime | None
    resets_at: datetime


class PurposeUsage(BaseModel):
    purpose: str
    input_tokens: int
    output_tokens: int
    cost: float


class LLMUsageOut(BaseModel):
    today_cost: float
    month_cost: float
    daily_budget: float
    monthly_budget: float
    currency: str
    by_purpose: list[PurposeUsage]
    enabled: bool
    key_set: bool
    status: dict[str, object]


class UsageOut(BaseModel):
    youtube: YouTubeUsage
    llm: LLMUsageOut


router = APIRouter(prefix="/api/usage", tags=["usage"])


@router.get("")
def usage(db: Session = Depends(get_db)) -> UsageOut:
    soft, hard = quota.limits(db)
    return UsageOut(
        youtube=YouTubeUsage(
            units_today=quota.units_today(db),
            soft_limit=soft,
            hard_limit=hard,
            by_operation=[
                OperationUnits(operation=o, units=u)
                for o, u in sorted(quota.by_operation_today(db).items())
            ],
            paused_until=quota.paused_until(db),
            resets_at=quota.next_reset(),
        ),
        llm=LLMUsageOut(**llm.usage_summary(db)),
    )
