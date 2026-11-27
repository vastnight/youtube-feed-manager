from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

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
    try:
        updated = update_app_settings(db, patch)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if patch.sync_interval_minutes:
        from app.jobs.tasks import reschedule

        reschedule(updated.sync_interval_minutes)
    return updated
