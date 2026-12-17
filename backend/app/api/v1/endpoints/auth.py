from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response

from app.api.v1.auth_common import (
    DB,
    Accepted,
    EmailRequest,
    PasswordSetup,
    Registration,
    Verification,
)
from app.core import csrf
from app.services import registration, sessions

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
