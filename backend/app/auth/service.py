"""Google OAuth for a "Desktop app" client: loopback redirect, PKCE and a random `state`
(plan §4.1, §9a). Only the refresh token is persisted, in the secret store."""

import base64
import hashlib
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app import http
from app.config import get_settings
from app.db import utcnow
from app.security.secrets import get_secret_store
from app.state import get_state, set_state

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
REFRESH_TOKEN_KEY = "google_refresh_token"
# While the consent screen is in "Testing", Google expires refresh tokens after 7 days.
TESTING_TOKEN_LIFETIME = timedelta(days=7)
WARN_FROM_DAY = 5
STATE_TTL_S = 600


class AuthError(Exception):
    pass


class AuthExpired(AuthError):
    """Google rejected the refresh token (invalid_grant): the user must sign in again."""


class NotSignedIn(AuthError):
    pass


@dataclass
class _Pending:
    verifier: str
    created: float


_pending: dict[str, _Pending] = {}
_access: dict[str, Any] = {}
_lock = threading.Lock()


def redirect_uri() -> str:
    return f"{get_settings().api_origin}/api/auth/callback"


def is_configured() -> bool:
    s = get_settings()
    return bool(s.google_client_id and s.google_client_secret)


def start_login() -> str:
    if not is_configured():
        raise AuthError("Google sign-in is not configured (SUBFEED_GOOGLE_CLIENT_ID).")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    state = secrets.token_urlsafe(32)
    now = time.monotonic()
    with _lock:
        for key in [k for k, p in _pending.items() if now - p.created > STATE_TTL_S]:
            del _pending[key]
        _pending[state] = _Pending(verifier, now)
    params = {
        "client_id": get_settings().google_client_id,
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": SCOPE,
        "state": state,
        "code_challenge": challenge.rstrip(b"=").decode(),
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def complete_login(db: Session, code: str, state: str) -> None:
    with _lock:
        pending = _pending.pop(state, None)
    if pending is None or time.monotonic() - pending.created > STATE_TTL_S:
        raise AuthError("Sign-in request expired or was not started by this app.")
    s = get_settings()
    with http.client() as c:
        resp = c.post(
            TOKEN_URL,
            data={
                "client_id": s.google_client_id,
                "client_secret": s.google_client_secret,
                "code": code,
                "code_verifier": pending.verifier,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri(),
            },
        )
    if resp.status_code != 200:
        raise AuthError("Google refused the sign-in code.")
    tokens = resp.json()
    refresh = tokens.get("refresh_token")
    if not refresh:
        raise AuthError("Google did not return a refresh token.")
    get_secret_store().set(REFRESH_TOKEN_KEY, refresh)
    _cache_access(tokens)
    set_state(db, "auth", {"status": "signed_in", "signed_in_at": utcnow().isoformat()})


def _cache_access(tokens: dict[str, Any]) -> None:
    with _lock:
        _access["token"] = tokens["access_token"]
        _access["expires"] = time.monotonic() + int(tokens.get("expires_in", 3600)) - 60


def access_token(db: Session, *, force_refresh: bool = False) -> str:
    with _lock:
        if not force_refresh and _access.get("token") and time.monotonic() < _access["expires"]:
            return str(_access["token"])
    refresh = get_secret_store().get(REFRESH_TOKEN_KEY)
    if not refresh:
        raise NotSignedIn("Not signed in to Google.")
    s = get_settings()
    with http.client() as c:
        resp = c.post(
            TOKEN_URL,
            data={
                "client_id": s.google_client_id,
                "client_secret": s.google_client_secret,
                "refresh_token": refresh,
                "grant_type": "refresh_token",
            },
        )
    if resp.status_code == 400 and resp.json().get("error") == "invalid_grant":
        mark_expired(db, "Google ended the session (sign-ins expire after 7 days in Testing).")
        raise AuthExpired("Sign-in expired")
    if resp.status_code != 200:
        raise AuthError(f"Token refresh failed ({resp.status_code}).")
    tokens = resp.json()
    _cache_access(tokens)
    return str(tokens["access_token"])


def mark_expired(db: Session, reason: str) -> None:
    current = get_state(db, "auth", {}) or {}
    set_state(db, "auth", {**current, "status": "expired", "reason": reason})
    with _lock:
        _access.clear()


def logout(db: Session) -> None:
    store = get_secret_store()
    refresh = store.get(REFRESH_TOKEN_KEY)
    if refresh:
        try:
            with http.client(timeout=5) as c:
                c.post(REVOKE_URL, params={"token": refresh})
        except Exception:
            pass  # best effort; the local token is deleted either way
    store.delete(REFRESH_TOKEN_KEY)
    with _lock:
        _access.clear()
    # The library and its watched state are kept (plan §4.1).
    set_state(db, "auth", {"status": "signed_out"})


def status(db: Session) -> dict[str, Any]:
    state = get_state(db, "auth", {}) or {}
    st = state.get("status", "signed_out")
    if st == "signed_in" and not get_secret_store().get(REFRESH_TOKEN_KEY):
        st = "signed_out"
    result: dict[str, Any] = {
        "configured": is_configured(),
        "status": st,
        "signed_in_at": state.get("signed_in_at"),
        "reason": state.get("reason") if st == "expired" else None,
        "expires_in_days": None,
        "warn": False,
    }
    if st == "signed_in" and state.get("signed_in_at"):
        signed_in = datetime.fromisoformat(state["signed_in_at"])
        remaining = signed_in + TESTING_TOKEN_LIFETIME - utcnow()
        days = max(0, remaining.days + (1 if remaining.seconds else 0))
        result["expires_in_days"] = days
        result["warn"] = (utcnow() - signed_in) >= timedelta(days=WARN_FROM_DAY)
    return result
