from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from pydantic import BaseModel, Field

from app.api.v1.auth_common import (
    DB,
    Accepted,
    Account,
    EmailRequest,
    Identity,
    PasswordSetup,
    Registration,
    Verification,
)
from app.core import csrf
from app.core.config import settings
from app.services import registration, sessions
from app.services.login import login as perform_login

router = APIRouter(
    prefix="/auth", tags=["auth"], dependencies=[Depends(csrf.browser_guard)]
)


@router.get("/csrf", status_code=204)
def get_csrf(request: Request, response: Response, db: DB):
    raw = request.cookies.get("refresh_token")
    row = sessions.lookup(db, raw) if raw else None
    scope = row.family_id if row else "public"
    if not csrf.valid_signature(request.cookies.get("csrf_token", ""), scope):
        csrf.set_csrf_cookie(response, csrf.signed_token(scope))


@router.post("/register", status_code=202)
def register(data: Registration, db: DB, tasks: BackgroundTasks) -> Accepted:
    registration.register(db, data, tasks)
    return Accepted()


@router.post("/verify-email", status_code=204)
def verify_email(data: Verification, db: DB):
    registration.consume(db, data.token)


@router.post("/resend-verification", status_code=202)
def resend(data: EmailRequest, db: DB, tasks: BackgroundTasks) -> Accepted:
    registration.resend(db, data.email, tasks)
    return Accepted()


@router.post("/set-password", status_code=204)
def set_password(data: PasswordSetup, db: DB):
    registration.consume(db, data.token, data.new_password)


class Login(EmailRequest):
    password: str = Field(min_length=1, max_length=128, repr=False)


class SessionTokens(BaseModel):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"
    expires_in: Literal[900] = 900
    user: Account


def respond(response, user, tokens, first=False, expires=None):
    access, raw, sid = tokens
    response.set_cookie(
        "refresh_token",
        raw,
        httponly=True,
        samesite="strict",
        secure=settings.app_env == "production",
        path=settings.api_v1_prefix + "/auth",
        max_age=7 * 86400 if first else None,
        expires=expires,
    )
    if first:
        csrf.set_csrf_cookie(response, csrf.signed_token(sid))
    return SessionTokens(access_token=access, user=Account.of(user))


@router.post("/login")
def login(data: Login, db: DB, request: Request, response: Response) -> SessionTokens:
    return respond(
        response,
        *perform_login(db, data, request.headers.get("user-agent")),
        first=True,
    )


def refresh_cookie(db, request):
    raw = request.cookies.get("refresh_token", "")
    row = sessions.lookup(db, raw) if raw else None
    if row:
        csrf.require_family(request, row.family_id)
    return raw, row


@router.post("/refresh")
def refresh(db: DB, request: Request, response: Response) -> SessionTokens:
    raw, old = refresh_cookie(db, request)
    return respond(
        response,
        *sessions.rotate(db, raw, request.headers.get("user-agent")),
        expires=old.expires_at,
    )


def clear(response: Response):
    response.delete_cookie(
        "refresh_token",
        path=settings.api_v1_prefix + "/auth",
        httponly=True,
        samesite="strict",
        secure=settings.app_env == "production",
    )
    csrf.set_csrf_cookie(response, csrf.signed_token())


@router.post("/logout", status_code=204)
def logout(db: DB, request: Request, response: Response):
    _, row = refresh_cookie(db, request)
    if row:
        sessions.lock_user(db, row.user_id)
        sessions.revoke(db, row.user_id, row.family_id)
    clear(response)


@router.post("/logout-all", status_code=204)
def logout_all(db: DB, identity: Identity, response: Response):
    sessions.revoke(db, identity[0].id)
    clear(response)
