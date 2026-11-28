"""Imports: subscriptions from the API, and Google Takeout files (plan §4.1 option C, §4.6)."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.service import AuthError
from app.channels import importer
from app.db import get_db
from app.watch import takeout
from app.youtube.client import YouTubeClient, YouTubeError
from app.youtube.quota import QuotaError

router = APIRouter(prefix="/api/import", tags=["import"])

MAX_UPLOAD_BYTES = 60 * 1024 * 1024


class ImportOut(BaseModel):
    kind: Literal["subscriptions", "watch_history"]
    total: int
    added: int
    detail: str


@router.post("/subscriptions")
def import_subscriptions(db: Session = Depends(get_db)) -> ImportOut:
    try:
        with YouTubeClient(db, manual=True) as yt:
            res = importer.import_from_api(db, yt)
    except (AuthError, QuotaError, YouTubeError) as e:
        raise HTTPException(409, str(e)) from e
    return ImportOut(
        kind="subscriptions",
        total=res.total,
        added=res.added,
        detail=f"{res.total} subscriptions, {res.added} new, {res.unsubscribed} removed.",
    )


async def read_limited(file: UploadFile) -> bytes:
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large.")
    return raw


@router.post("/takeout")
async def import_takeout(file: UploadFile, db: Session = Depends(get_db)) -> ImportOut:
    name = (file.filename or "").lower()
    raw = await read_limited(file)
    try:
        if name.endswith(".csv"):
            res = importer.import_from_takeout_csv(db, raw)
            return ImportOut(
                kind="subscriptions",
                total=res.total,
                added=res.added,
                detail=f"{res.total} subscriptions imported, {res.added} new.",
            )
        if name.endswith(".json"):
            wh = takeout.import_watch_history(db, raw)
            return ImportOut(
                kind="watch_history",
                total=wh.total,
                added=wh.added,
                detail=f"{wh.total} views read, {wh.added} new, {wh.matched} library videos "
                "marked watched.",
            )
    except (ValueError, UnicodeDecodeError) as e:
        raise HTTPException(422, str(e)) from e
    raise HTTPException(422, "Pick subscriptions.csv or watch-history.json from Google Takeout.")
