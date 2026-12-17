from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, Field

from app.api.v1.auth_common import (
    DB,
    Accepted,
    EmailRequest,
    Identity,
    Password,
    Payload,
    Token,
)
from app.core.csrf import browser_guard
from app.services import passwords

router = APIRouter(tags=["passwords"], dependencies=[Depends(browser_guard)])


class CodeCheck(EmailRequest):
    code: str = Field(pattern=r"^[0-9]{6}$", min_length=6, max_length=6, repr=False)


class Proof(BaseModel):
    reset_token: str
    expires_in: int = 600


class Reset(Payload):
    reset_token: Token
    new_password: Password


class Change(Payload):
    current_password: str = Field(min_length=1, max_length=128, repr=False)
    new_password: Password


@router.post("/auth/password/forgot", status_code=202)
def forgot(data: EmailRequest, db: DB, tasks: BackgroundTasks) -> Accepted:
    passwords.forgot(db, data.email, tasks)
    return Accepted()


@router.post("/auth/password/verify")
def verify(data: CodeCheck, db: DB) -> Proof:
    return Proof(reset_token=passwords.check(db, data.email, data.code))


@router.post("/auth/password/reset", status_code=204)
def reset(data: Reset, db: DB):
    passwords.reset(db, data.reset_token, data.new_password)


@router.patch("/users/me/password", status_code=204)
def change(data: Change, db: DB, identity: Identity):
    passwords.change(db, identity[0], data.current_password, data.new_password)
