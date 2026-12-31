"""The HTTP API. Run with ``uvicorn prepmitra_api.main:app``."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prepmitra_ai import AIProvider, build_provider
from prepmitra_core import db
from prepmitra_core.pipeline.runner import recover_interrupted, run_pending
from prepmitra_core.settings import Settings, get_settings
from prepmitra_core.startup import prepare_database
from prepmitra_core.storage import LocalStorage, Storage, build_storage, check_storage

from . import keep_awake
from .routers import auth, beliefs, exams, learning, local_storage, mocks, practice_sets

log = logging.getLogger("prepmitra.api")


def provider_from_settings(settings: Settings) -> tuple[AIProvider | None, str]:
    """Build the AI provider. Returns it with a note for the user when it could not be built."""
    try:
        provider = build_provider(
            settings.ai_provider,
            openai_api_key=settings.openai_api_key,
            openai_model=settings.openai_model,
            openai_vision_model=settings.openai_vision_model,
            openai_image_detail=settings.openai_image_detail,
        )
    except ValueError as exc:
        log.error("AI is off: %s", exc)
        return None, f"AI is off: {exc}. Add it to .env or the host's settings, then restart."
    return provider, ""


WORKER_POLL_SECONDS = 1.0
STORAGE_CHECK_DELAY_SECONDS = 30.0


def _check_storage_later(storage: Storage, delay: float = STORAGE_CHECK_DELAY_SECONDS) -> None:
    """Report wrong storage settings in the log, without holding up the start.

    A sleeping host starts the API for a visitor who is waiting, so the check runs
    after their first requests have been answered.
    """
    time.sleep(delay)
    try:
        log.info("Uploads are kept in %s.", check_storage(storage))
    except Exception as exc:
        log.error("Uploads will fail until this is fixed. %s", exc)


def _work_until(stop: threading.Event, app: FastAPI) -> None:
    """The worker's loop, for when it runs inside the API process (EMBEDDED_WORKER)."""
    try:
        recover_interrupted()
    except Exception:
        log.exception("Could not check for interrupted jobs.")
    while not stop.is_set():
        try:
            ran = run_pending(app.state.storage, app.state.ai, app.state.settings, limit=1)
        except Exception:  # a database blip must not end the loop for good
            log.exception("The embedded worker hit an error and will carry on.")
            ran = 0
        if ran == 0:
            stop.wait(WORKER_POLL_SECONDS)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    stop = threading.Event()
    worker: threading.Thread | None = None
    if app.state.settings.embedded_worker:
        worker = threading.Thread(
            target=_work_until, args=(stop, app), name="embedded-worker", daemon=True
        )
        worker.start()
        log.info("Embedded worker started.")
    urls = [u.strip() for u in app.state.settings.keep_awake_urls.split(",") if u.strip()]
    if urls:
        threading.Thread(
            target=keep_awake.run,
            args=(
                stop,
                urls,
                app.state.settings.keep_awake_hours,
                app.state.settings.keep_awake_utc_offset,
            ),
            name="keep-awake",
            daemon=True,
        ).start()
    yield
    stop.set()
    if worker is not None:
        worker.join(timeout=10)


def create_app(
    settings: Settings | None = None,
    storage: Storage | None = None,
    ai: AIProvider | None = None,
    configure_db: bool = True,
) -> FastAPI:
    settings = settings or get_settings()
    if configure_db:
        db.configure(settings.database_url)

    app = FastAPI(title="PrepMitra API", version="0.1.0", lifespan=_lifespan)
    app.state.settings = settings
    app.state.storage = storage or build_storage(settings)
    app.state.ai, app.state.ai_note = (
        (ai, "") if ai is not None else provider_from_settings(settings)
    )

    if settings.auth_dev_login:
        log.warning("AUTH_DEV_LOGIN is on: anyone can sign in without a password.")
    if settings.session_secret.startswith("dev-only"):
        log.warning("SESSION_SECRET is the development default. Set a real one before hosting.")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            origin.strip() for origin in settings.web_origin.split(",") if origin.strip()
        ],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
        # How long a browser may remember that this is allowed, so it does not ask
        # again before every request.
        max_age=86400,
    )

    for module in (auth, exams, mocks, learning, practice_sets, beliefs):
        app.include_router(module.router, prefix="/v1")
    if isinstance(app.state.storage, LocalStorage):
        app.include_router(local_storage.router, prefix="/v1")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def app() -> FastAPI:  # uvicorn --factory entry point
    # uvicorn sets up only its own loggers; without this the app's own messages
    # below WARNING (worker start, each job) never reach the host's log.
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = get_settings()
    if settings.prepare_database_on_start:
        db.configure(settings.database_url)
        prepare_database(settings)
    application = create_app(settings)
    threading.Thread(
        target=_check_storage_later, args=(application.state.storage,), daemon=True
    ).start()
    return application
