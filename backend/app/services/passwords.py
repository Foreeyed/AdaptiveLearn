import hmac
import secrets
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models import PasswordResetCode as Code
from app.models import User
from app.models.common import utc_now
from app.services import mail, sessions
from app.services.login import counter


def latest(db: Session, uid):
    return db.scalar(
        select(Code)
        .where(Code.user_id == uid)
        .order_by(Code.created_at.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )


def invalidate(row, now):
    if row and not row.used_at:
        if row.verified_at:
            if row.reset_expires_at > now:
                row.used_at = now
        else:
            row.attempts_count = 5


def code_mac(email, code):
    return hmac.digest(sessions.key("reset"), f"{email}:{code}".encode(), "sha256")


def forgot(db, email, tasks):
    mail.check_mail()
    sessions.key("reset")
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    if (
        not user
        or user.status != "active"
        or not user.email_verified_at
        or not user.password_hash
    ):
        return
    row = latest(db, user.id)
    now = utc_now()
    if row and now - row.created_at < timedelta(seconds=60):
        return
    invalidate(row, now)
    code = f"{secrets.randbelow(1000000):06d}"
    db.add(
        Code(
            user_id=user.id,
            code_hash=code_mac(email, code),
            created_at=now,
            expires_at=now + timedelta(minutes=10),
        )
    )
    tasks.add_task(mail.send, email, "reset", code)


def check(db, email, code):
    limit = counter(db, "reset", email)
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    row = latest(db, user.id) if user and user.status == "active" else None
    now = utc_now()
    if row and not row.verified_at and row.expires_at > now and row.attempts_count < 5:
        row.attempts_count += 1
        if hmac.compare_digest(code_mac(email, code), row.code_hash):
            token = secrets.token_urlsafe(32)
            row.verified_at = now
            row.reset_token_hash = sessions.digest(token)
            row.reset_expires_at = now + timedelta(minutes=10)
            return token
    limit.failures += 1
    raise sessions.RecordedRefusal(400)


def replace(db, user, password):
    user.password_hash = hash_password(password)
    invalidate(latest(db, user.id), utc_now())
    sessions.revoke(db, user.id)


def reset(db, token, password):
    hashed = sessions.digest(token)
    uid = db.scalar(select(Code.user_id).where(Code.reset_token_hash == hashed))
    if not uid:
        raise HTTPException(400)
    user = sessions.lock_user(db, uid)
    row = latest(db, uid)
    if (
        user.status != "active"
        or row.reset_token_hash != hashed
        or row.used_at
        or row.reset_expires_at <= utc_now()
    ):
        raise HTTPException(400)
    replace(db, user, password)


def change(db, user, current, password):
    if not verify_password(current, user.password_hash):
        raise HTTPException(400)
    replace(db, user, password)
