"""UI preferences (feed layout, last filters...). Free-form JSON per key."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.state import UserPref

router = APIRouter(prefix="/api/prefs", tags=["prefs"])

ALLOWED_KEYS = {"feed_layout", "feed_filters", "channels_sort", "pick_prompt_last", "popup_hint"}


class PrefValue(BaseModel):
    value: Any


@router.get("")
def list_prefs(db: Session = Depends(get_db)) -> dict[str, Any]:
    return {p.key: p.value for p in db.scalars(select(UserPref))}


@router.put("/{key}")
def put_pref(key: str, body: PrefValue, db: Session = Depends(get_db)) -> PrefValue:
    from fastapi import HTTPException

    if key not in ALLOWED_KEYS:
        raise HTTPException(404, "Unknown preference")
    row = db.get(UserPref, key)
    if row is None:
        db.add(UserPref(key=key, value=body.value))
    else:
        row.value = body.value
    db.commit()
    return body
