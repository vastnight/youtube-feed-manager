from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import service
from app.config import get_settings
from app.db import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])


class AuthStatus(BaseModel):
    configured: bool
    status: Literal["signed_out", "signed_in", "expired"]
    signed_in_at: str | None
    reason: str | None
    expires_in_days: int | None
    warn: bool


class LoginStart(BaseModel):
    auth_url: str


@router.get("/status")
def auth_status(db: Session = Depends(get_db)) -> AuthStatus:
    return AuthStatus(**service.status(db))


@router.post("/login")
def login() -> LoginStart:
    try:
        return LoginStart(auth_url=service.start_login())
    except service.AuthError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/callback", include_in_schema=False)
def callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    target = get_settings().frontend_origin
    if error or not code or not state:
        return RedirectResponse(f"{target}/settings?signin=cancelled", status_code=303)
    try:
        service.complete_login(db, code, state)
    except service.AuthError:
        return RedirectResponse(f"{target}/settings?signin=failed", status_code=303)
    return RedirectResponse(f"{target}/feed?signin=ok", status_code=303)


@router.post("/logout")
def logout(db: Session = Depends(get_db)) -> AuthStatus:
    service.logout(db)
    return AuthStatus(**service.status(db))
