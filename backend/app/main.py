"""FastAPI application factory. Serves the JSON API under /api and the PWA at /."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api.routes import router
from .config import Settings, get_settings
from .db import open_db
from .repository import Repository
from .scheduler.checker import run_check

log = logging.getLogger("pawtrack")


async def _reminder_loop(settings: Settings) -> None:
    """Optional in-process scheduler (SCHEDULER_INTERVAL_SECONDS > 0)."""
    interval = max(30, settings.scheduler_interval_seconds)

    def _run_once() -> None:
        with open_db(settings.database_path) as conn:
            run_check(Repository(conn), settings)

    while True:
        try:
            await asyncio.to_thread(_run_once)
        except Exception:  # keep the loop alive no matter what
            log.exception("background reminder check failed")
        await asyncio.sleep(interval)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with open_db(settings.database_path):
            pass  # create tables / run migrations once at startup
        task = None
        if settings.scheduler_interval_seconds > 0:
            task = asyncio.create_task(_reminder_loop(settings))
            log.info("in-app reminder scheduler every %ss", settings.scheduler_interval_seconds)
        try:
            yield
        finally:
            if task:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    app = FastAPI(title="PawTrack API", version="1.0.0", lifespan=lifespan)
    app.state.settings = settings

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.include_router(router)

    frontend = Path(settings.frontend_dir)
    if frontend.is_dir():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    else:
        log.warning("frontend directory %s not found; serving API only", frontend)
    return app


app = create_app()
