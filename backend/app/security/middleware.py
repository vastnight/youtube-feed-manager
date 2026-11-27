"""Local-API hardening (plan §9a): Host check against DNS rebinding, a per-launch token in a
custom header for every state-changing request (CSRF), and strict CORS."""

import secrets

from fastapi import FastAPI
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.config import Settings

APP_TOKEN = secrets.token_urlsafe(32)
HEADER = "X-App-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# The OAuth redirect from Google is a plain browser GET and carries `state` + PKCE instead.


class AppTokenMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if (
            request.method not in SAFE_METHODS
            and request.url.path.startswith("/api/")
            and not secrets.compare_digest(request.headers.get(HEADER, ""), APP_TOKEN)
        ):
            return JSONResponse({"detail": "Missing or invalid app token."}, status_code=403)
        return await call_next(request)


def install(app: FastAPI, settings: Settings) -> None:
    if not settings.disable_app_token:
        app.add_middleware(AppTokenMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin, settings.api_origin],
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", HEADER],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
