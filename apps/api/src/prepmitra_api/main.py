"""The HTTP API. Run with ``uvicorn prepmitra_api.main:app``."""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prepmitra_ai import AIProvider, build_provider
from prepmitra_core import db
from prepmitra_core.settings import Settings, get_settings
from prepmitra_core.storage import LocalStorage, Storage, build_storage

from .routers import auth, exams, learning, local_storage, mocks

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
        return None, f"AI is off: {exc}. Add it to .env and restart."
    return provider, ""


def create_app(
    settings: Settings | None = None,
    storage: Storage | None = None,
    ai: AIProvider | None = None,
    configure_db: bool = True,
) -> FastAPI:
    settings = settings or get_settings()
    if configure_db:
        db.configure(settings.database_url)

    app = FastAPI(title="PrepMitra API", version="0.1.0")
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
        allow_origins=[settings.web_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    for module in (auth, exams, mocks, learning):
        app.include_router(module.router, prefix="/v1")
    if isinstance(app.state.storage, LocalStorage):
        app.include_router(local_storage.router, prefix="/v1")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def app() -> FastAPI:  # uvicorn --factory entry point
    return create_app()
