"""Shared request dependencies: database session, storage, AI, signed-in user."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from prepmitra_ai import AIProvider
from prepmitra_core import db
from prepmitra_core.models import Mock, Question, User
from prepmitra_core.pipeline.context import PipelineContext
from prepmitra_core.settings import Settings
from prepmitra_core.storage import Storage
from sqlalchemy.orm import Session

COOKIE_NAME = "pm_session"


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_storage(request: Request) -> Storage:
    return request.app.state.storage


def get_ai(request: Request) -> AIProvider | None:
    return request.app.state.ai


def get_session() -> Iterator[Session]:
    session = db.new_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _serializer(settings: Settings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.session_secret, salt="session")


def make_session_token(settings: Settings, user_id: uuid.UUID) -> str:
    return _serializer(settings).dumps({"uid": str(user_id)})


def current_user(
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> User:
    # A website on another address sends the token itself. One on the API's own
    # address (through a proxy) sends the cookie.
    scheme, _, sent = request.headers.get("Authorization", "").partition(" ")
    token = sent.strip() if scheme.lower() == "bearer" and sent.strip() else None
    token = token or request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(401, "Sign in to continue.")
    try:
        data = _serializer(settings).loads(token, max_age=settings.session_days * 86400)
        user_id = uuid.UUID(data["uid"])
    except (BadSignature, KeyError, ValueError) as exc:
        raise HTTPException(401, "Your session has expired. Sign in again.") from exc
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


def get_context(
    session: Session = Depends(get_session),
    storage: Storage = Depends(get_storage),
    ai: AIProvider | None = Depends(get_ai),
    settings: Settings = Depends(get_settings),
) -> PipelineContext:
    return PipelineContext(session=session, storage=storage, ai=ai, settings=settings)


# ---------- data isolation ----------
# Every read of a user's data goes through these two functions, so one user can
# never reach another user's mock. A mock that belongs to someone else looks
# exactly like one that does not exist.


def owned_mock(session: Session, user: User, mock_id: uuid.UUID) -> Mock:
    mock = session.get(Mock, mock_id)
    if mock is None or mock.user_id != user.id:
        raise HTTPException(404, "Mock not found.")
    return mock


def owned_question(session: Session, user: User, question_id: uuid.UUID) -> tuple[Mock, Question]:
    question = session.get(Question, question_id)
    if question is None:
        raise HTTPException(404, "Question not found.")
    mock = session.get(Mock, question.mock_id)
    if mock is None or mock.user_id != user.id:
        raise HTTPException(404, "Question not found.")
    return mock, question
