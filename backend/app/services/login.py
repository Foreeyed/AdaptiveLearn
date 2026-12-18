import hmac
import math
import secrets
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models import OperationLimit, User
from app.models.common import utc_now
from app.services import sessions

_dummy = hash_password(secrets.token_urlsafe())


def counter(db: Session, operation: str, subject: str):
    now = utc_now()
    start = now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0)
    identity = {
        "operation": operation,
        "subject_hash": hmac.digest(sessions.key("limits"), subject.encode(), "sha256"),
        "window_start": start,
    }
    db.execute(
        insert(OperationLimit)
        .values(**identity, expires_at=start + timedelta(minutes=15))
        .on_conflict_do_nothing()
    )
    row = db.get(OperationLimit, identity, with_for_update=True, populate_existing=True)
    if row.failures >= (10 if operation == "join" else 5):
        raise HTTPException(
            429,
            headers={
                "Retry-After": str(
                    max(1, math.ceil((row.expires_at - now).total_seconds()))
                )
            },
        )
    return row


def login(db: Session, data, agent: str | None):
    limit = counter(db, "login", data.email)
    user = db.scalar(select(User).where(User.email == data.email).with_for_update())
    hashed = user.password_hash if user else None
    valid = verify_password(data.password, hashed or _dummy)
    if not valid or not hashed or not user.email_verified_at or user.status != "active":
        limit.failures += 1
        raise sessions.RecordedRefusal(
            401,
            "Не удалось выполнить вход. Проверьте данные и подтверждение электронной почты.",
        )
    return user, sessions.issue(db, user, agent)
