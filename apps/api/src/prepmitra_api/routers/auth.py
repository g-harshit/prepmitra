"""Sign-in with Google, sign-out and the user's profile."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from prepmitra_core.models import User
from prepmitra_core.settings import Settings
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import COOKIE_NAME, current_user, get_session, get_settings, make_session_token
from ..schemas import DevSignIn, GoogleSignIn, PublicConfig, SignedIn, UserOut, UserUpdate

router = APIRouter(tags=["auth"])


def _start_session(response: Response, settings: Settings, user: User) -> SignedIn:
    """Sign the user in both ways: a cookie for a website on the API's own address,
    and the same token in the answer for a website on another one."""
    token = make_session_token(settings, user.id)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    return SignedIn(**UserOut.model_validate(user).model_dump(), token=token)


def verify_google_credential(credential: str, client_id: str) -> dict:
    """Check a Google ID token and return its claims."""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token

    return id_token.verify_oauth2_token(credential, google_requests.Request(), client_id)


@router.get("/config", response_model=PublicConfig)
def public_config(request: Request, settings: Settings = Depends(get_settings)) -> PublicConfig:
    return PublicConfig(
        google_client_id=settings.google_client_id,
        dev_login=settings.auth_dev_login,
        ai_enabled=request.app.state.ai is not None,
        ai_provider=settings.ai_provider,
        ai_note=request.app.state.ai_note,
        max_file_mb=settings.max_file_mb,
        max_pages=settings.max_pages,
    )


@router.post("/auth/google", response_model=SignedIn)
def sign_in_with_google(
    body: GoogleSignIn,
    response: Response,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> SignedIn:
    if not settings.google_client_id:
        raise HTTPException(503, "Google sign-in is not set up on this server.")
    try:
        claims = verify_google_credential(body.credential, settings.google_client_id)
    except Exception as exc:
        raise HTTPException(401, "Google could not confirm this sign-in.") from exc
    if not claims.get("email") or not claims.get("email_verified", False):
        raise HTTPException(401, "This Google account has no verified email address.")

    user = session.scalar(select(User).where(User.google_subject == claims["sub"]))
    if user is None:
        user = session.scalar(select(User).where(User.email == claims["email"]))
    if user is None:
        user = User(email=claims["email"])
        session.add(user)
    user.google_subject = claims["sub"]
    user.email = claims["email"]
    user.name = claims.get("name") or user.name or claims["email"].split("@")[0]
    session.flush()
    return _start_session(response, settings, user)


@router.post("/auth/dev", response_model=SignedIn)
def sign_in_for_development(
    body: DevSignIn,
    response: Response,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> SignedIn:
    """Sign in without Google. Exists only when AUTH_DEV_LOGIN is on."""
    if not settings.auth_dev_login:
        raise HTTPException(404, "Not found.")
    user = session.scalar(select(User).where(User.email == body.email))
    if user is None:
        user = User(email=body.email, name=body.name)
        session.add(user)
        session.flush()
    return _start_session(response, settings, user)


@router.post("/auth/logout", status_code=204)
def sign_out(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me", response_model=UserOut)
def read_profile(user: User = Depends(current_user)) -> User:
    return user


@router.patch("/me", response_model=UserOut)
def update_profile(body: UserUpdate, user: User = Depends(current_user)) -> User:
    user.explanation_language = body.explanation_language
    return user
