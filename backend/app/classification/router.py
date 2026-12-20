from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.classification import channels as ch_ai
from app.db import get_db
from app.jobs import runner
from app.llm import service as llm
from app.llm.provider import AIUnavailable, LLMError
from app.security.secrets import get_secret_store
from app.settings.service import get_app_settings

router = APIRouter(prefix="/api", tags=["ai"])


class ClassifyIn(BaseModel):
    scope: Literal["channels", "videos"] = "channels"
    channel_ids: list[str] = Field(default_factory=list, max_length=1000)
    video_ids: list[str] = Field(default_factory=list, max_length=1000)
    # False = only what hasn't been classified yet; True = re-run (always confirmed in the UI).
    rerun: bool = False


class EstimateOut(BaseModel):
    items: int
    input_tokens: int
    output_tokens: int
    cost: float
    currency: str


class JobStarted(BaseModel):
    job_id: int


class KeyIn(BaseModel):
    api_key: str = Field(min_length=10, max_length=300)


class AiStatus(BaseModel):
    state: str
    message: str
    kind: str | None
    until: str | None
    failures: int
    enabled: bool
    key_set: bool


def _estimate(db: Session, body: ClassifyIn) -> EstimateOut:
    if body.scope == "channels":
        chans = ch_ai.select_channels(db, body.channel_ids or None, not body.rerun)
        return EstimateOut(**ch_ai.estimate_channels(db, chans).__dict__)
    from app.classification import videos as v_ai

    return EstimateOut(
        **v_ai.estimate_videos(db, body.channel_ids, body.video_ids, body.rerun).__dict__
    )


@router.post("/classify/estimate")
def classify_estimate(body: ClassifyIn, db: Session = Depends(get_db)) -> EstimateOut:
    return _estimate(db, body)


@router.post("/classify")
def classify(body: ClassifyIn, db: Session = Depends(get_db)) -> JobStarted:
    try:
        llm.get_provider(db)
    except AIUnavailable as e:
        raise HTTPException(409, str(e)) from e
    kind = "classify_channels" if body.scope == "channels" else "classify_videos"
    payload: dict[str, object] = {"channel_ids": body.channel_ids or None}
    if body.scope == "channels":
        payload["only_untagged"] = not body.rerun
    else:
        payload |= {"video_ids": body.video_ids or None, "rerun": body.rerun}
    try:
        return JobStarted(job_id=runner.start(kind, payload))
    except runner.JobBusy as e:
        raise HTTPException(409, str(e)) from e


@router.get("/ai/status")
def ai_status(db: Session = Depends(get_db)) -> AiStatus:
    return AiStatus(
        **llm.status(db), enabled=get_app_settings(db).ai_enabled, key_set=llm.api_key_set()
    )


@router.post("/ai/resume")
def ai_resume(db: Session = Depends(get_db)) -> AiStatus:
    llm.resume(db)
    return ai_status(db)


@router.post("/ai/test")
def ai_test(db: Session = Depends(get_db)) -> AiStatus:
    """Checks key and model with a free call (models.retrieve)."""
    llm.resume(db)
    try:
        provider = llm.get_provider(db)
        provider.health(model=get_app_settings(db).tagging_model)
        llm.on_success(db, provider)
    except AIUnavailable as e:
        raise HTTPException(409, str(e)) from e
    except LLMError as e:
        llm.on_failure(db, e, provider)
        if llm.served_locally(provider):  # not tracked by the API's status: report it here
            raise HTTPException(409, f"Local model: {e}") from e
    return ai_status(db)


@router.put("/settings/ai-key", status_code=204)
def set_key(body: KeyIn, db: Session = Depends(get_db)) -> None:
    """Write-only: the key is never sent back (plan §9a)."""
    get_secret_store().set(llm.API_KEY, body.api_key.strip())
    llm.resume(db)


@router.delete("/settings/ai-key", status_code=204)
def delete_key() -> None:
    get_secret_store().delete(llm.API_KEY)
