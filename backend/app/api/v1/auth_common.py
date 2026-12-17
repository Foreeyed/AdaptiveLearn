from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.csrf import SAFE_METHODS, require_family
from app.core.database import get_session_factory
from app.core.security import validate_new_password
from app.models import User
from app.repositories.users import lock_admin_bootstrap
from app.services.admin import normalize_email
from app.services.sessions import RecordedRefusal, authenticate


def transaction():
    with get_session_factory()() as db:
        try:
            try:
                yield db
            except RecordedRefusal:
                db.commit()
                raise
            db.commit()
        except SQLAlchemyError:
            raise HTTPException(503) from None


DB = Annotated[Session, Depends(transaction, scope="function")]


def password_policy(value: str):
    validate_new_password(value)
    return value


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00]+$"
    ),
]
Password = Annotated[
    str,
    Field(min_length=15, max_length=128, repr=False),
    AfterValidator(password_policy),
]
Token = Annotated[str, Field(min_length=1, max_length=512, repr=False)]


class EmailRequest(Payload):
    email: Annotated[str, AfterValidator(normalize_email)]


class Person(EmailRequest):
    first_name: Name
    last_name: Name


class Registration(Person):
    password: Password


class Verification(Payload):
    token: Token


class PasswordSetup(Verification):
    new_password: Password


class Accepted(BaseModel):
    message: str = "Если действие доступно, мы отправим письмо с инструкциями."


def current(request: Request, db: DB):
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        raise HTTPException(401)
    user, sid = authenticate(db, token)
    if request.method not in SAFE_METHODS:
        require_family(request, sid)
    return user, sid


def administrator(request: Request, db: DB):
    # Serialize role changes before locking either actor or target.
    lock_admin_bootstrap(db)
    user, _ = current(request, db)
    if user.role != "admin":
        raise HTTPException(403)
    return user


Admin = Annotated[User, Depends(administrator)]
Identity = Annotated[tuple[User, UUID], Depends(current)]


class Account(BaseModel):
    id: UUID
    email: str
    first_name: str
    last_name: str
    role: Literal["admin", "teacher", "student"]
    status: Literal["active", "blocked"]
    email_verified: bool

    @classmethod
    def of(cls, user: User):
        return cls(
            id=user.id,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            role=user.role,
            status=user.status,
            email_verified=user.email_verified_at is not None,
        )
