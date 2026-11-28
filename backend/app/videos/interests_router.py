from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db, utcnow
from app.jobs import runner
from app.tags.models import Tag
from app.videos import scoring
from app.youtube.ids import is_video_id

router = APIRouter(prefix="/api", tags=["interests"])


class Interest(BaseModel):
    tag_id: int
    name: str
    weight: float
    explicit: Literal[-1, 0, 1]


class ExplicitIn(BaseModel):
    explicit: Literal[-1, 0, 1]


class PickIn(BaseModel):
    video_id: str
    rank: int = Field(ge=0, le=100)
    good: bool


class PickStats(BaseModel):
    answered: int
    good: int
    precision_at_10: float | None


@router.get("/interests")
def list_interests(db: Session = Depends(get_db)) -> list[Interest]:
    m = scoring.build_model(db)
    return [
        Interest(
            tag_id=t.id,
            name=t.name,
            weight=round(m.tag_aff.get(t.id, 0.0), 3),
            explicit=int(m.explicit.get(t.id, 0)),
        )  # type: ignore[arg-type]
        for t in db.scalars(select(Tag).order_by(Tag.name))
    ]


@router.put("/interests/{tag_id}")
def set_interest(tag_id: int, body: ExplicitIn, db: Session = Depends(get_db)) -> ExplicitIn:
    if db.get(Tag, tag_id) is None:
        raise HTTPException(404, "Tag not found")
    iw = db.get(scoring.InterestWeight, tag_id) or scoring.InterestWeight(tag_id=tag_id)
    iw.explicit_weight = float(body.explicit) if body.explicit else None
    iw.updated_at = utcnow()
    db.add(iw)
    db.commit()
    return body


@router.post("/feedback/pick")
def pick_feedback(body: PickIn, db: Session = Depends(get_db)) -> PickStats:
    if not is_video_id(body.video_id):
        raise HTTPException(422, "Invalid video id")
    db.add(scoring.PickFeedback(video_id=body.video_id, rank=body.rank, good=body.good))
    db.commit()
    return pick_stats(db)


@router.get("/feedback/pick")
def pick_stats(db: Session = Depends(get_db)) -> PickStats:
    rows = list(db.scalars(select(scoring.PickFeedback).where(scoring.PickFeedback.rank < 10)))
    good = sum(r.good for r in rows)
    return PickStats(
        answered=len(rows), good=good, precision_at_10=round(good / len(rows), 2) if rows else None
    )


def _after_sync(db: Session, progress: runner.Progress) -> None:
    scoring.refresh_interest_weights(db)


runner.after_sync_hooks.append(_after_sync)
