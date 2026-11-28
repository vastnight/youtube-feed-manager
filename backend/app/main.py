"""App factory. Run with `uvicorn app.main:app` (see the Makefile)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import migrate, prefs
from app.assistant import router as chat_router
from app.auth import router as auth_router
from app.channels import router as channels_router
from app.classification import channels as _channel_ai  # noqa: F401  (registers jobs)
from app.classification import router as ai_router
from app.classification import videos as _video_ai  # noqa: F401  (registers jobs, feed hook)
from app.config import get_settings
from app.db import get_engine, session_factory
from app.imports import router as imports_router
from app.jobs import router as jobs_router
from app.jobs import tasks
from app.security import middleware
from app.settings import router as settings_router
from app.tags import router as tags_router
from app.tags.service import seed_starter_tags
from app.usage import router as usage_router
from app.videos import interests_router
from app.videos import router as videos_router

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    migrate.upgrade(get_engine())
    with session_factory()() as db:
        seed_starter_tags(db)
    if get_settings().start_scheduler:
        tasks.start_scheduler()
    yield
    tasks.stop_scheduler()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Subfeed", version="0.1.0", lifespan=lifespan)

    middleware.install(app, settings)

    @app.get("/api/session", tags=["meta"])
    def session() -> dict[str, str]:
        """The per-launch token for X-App-Token. Cross-site pages can't read this response:
        CORS only allows the app's own origin and the Host check blocks DNS rebinding."""
        return {"app_token": middleware.APP_TOKEN}

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    for r in (
        auth_router.router,
        channels_router.router,
        imports_router.router,
        jobs_router.router,
        settings_router.router,
        tags_router.router,
        videos_router.router,
        interests_router.router,
        ai_router.router,
        usage_router.router,
        chat_router.router,
        prefs.router,
    ):
        app.include_router(r)

    if FRONTEND_DIST.exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            return FileResponse(FRONTEND_DIST / "index.html")

    return app


app = create_app()
