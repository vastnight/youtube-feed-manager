from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.channels.models import Channel
from app.db import get_db
from app.settings.service import (
    AppSettings,
    AppSettingsPatch,
    get_app_settings,
    update_app_settings,
)

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
def read_settings(db: Session = Depends(get_db)) -> AppSettings:
    return get_app_settings(db)


@router.patch("")
def patch_settings(patch: AppSettingsPatch, db: Session = Depends(get_db)) -> AppSettings:
    before = get_app_settings(db).window_days
    try:
        updated = update_app_settings(db, patch)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if updated.window_days > before:
        # A longer window needs older uploads: the next sync re-reads each channel's uploads.
        db.execute(update(Channel).values(last_synced_at=None))
        db.commit()
    return updated
