from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.channels.models import Channel
from app.db import get_db

router = APIRouter(prefix="/api/channels", tags=["channels"])


class ChannelOut(BaseModel):
    id: str
    title: str
    handle: str | None
    thumbnail_url: str | None
    subscriber_count: int | None
    last_upload_at: datetime | None


@router.get("")
def list_channels(db: Session = Depends(get_db)) -> list[ChannelOut]:
    rows = db.scalars(
        select(Channel).where(Channel.is_subscribed.is_(True)).order_by(Channel.title)
    )
    return [ChannelOut.model_validate(c, from_attributes=True) for c in rows]
