"""Call inside a transaction. Serialize changes on the owner before locking tokens."""

import hmac
import secrets
from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import jwt
from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import RefreshSession as Refresh
from app.models import User
from app.models.common import utc_now

_dev_key = secrets.token_bytes(32)
ACCESS_SECONDS = 900


class RecordedRefusal(HTTPException):
    """The transaction must keep a security event despite the HTTP refusal."""


def key(purpose: str) -> bytes:
    raw = settings.auth_secret.get_secret_value().encode()
    if not raw and settings.app_env != "production":
        raw = _dev_key
    if len(raw) < 32:
        raise HTTPException(503)
    return hmac.digest(raw, purpose.encode(), "sha256")


def digest(token: str) -> bytes:
    return sha256(token.encode()).digest()


def lock_user(db: Session, user_id: UUID) -> User:
    # Serialize account changes while allowing FK checks from plan notifications.
    user = db.get(
        User, user_id, with_for_update={"key_share": True}, populate_existing=True
    )
    if user is None:
        raise HTTPException(401)
    return user


def check_user(user: User):
    if user.status != "active":
        raise HTTPException(403)
    if not user.email_verified_at or not user.password_hash:
        raise HTTPException(401)


def issue(db: Session, user: User, agent: str | None, previous: Refresh | None = None):
    check_user(user)
    now = utc_now()
    sid = previous.family_id if previous else uuid4()
    token = secrets.token_urlsafe(48)
    db.add(
        Refresh(
            user_id=user.id,
            family_id=sid,
            token_hash=digest(token),
            previous_id=previous.id if previous else None,
            created_at=now,
            expires_at=previous.expires_at if previous else now + timedelta(days=7),
            user_agent=agent.replace("\x00", "")[:512] if agent else None,
        )
    )
    db.flush()
    access = jwt.encode(
        {
            "sub": str(user.id),
            "sid": str(sid),
            "iat": now,
            "exp": now + timedelta(seconds=ACCESS_SECONDS),
            "jti": str(uuid4()),
        },
        key("access"),
        algorithm="HS256",
    )
    return access, token, sid


def authenticate(db: Session, token: str):
    try:
        claims = jwt.decode(
            token,
            key("access"),
            algorithms=["HS256"],
            options={"require": ["exp", "iat", "sub", "sid", "jti"]},
        )
        uid, sid = UUID(claims["sub"]), UUID(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
        raise HTTPException(401) from None
    user = lock_user(db, uid)
    check_user(user)
    if not db.scalar(
        select(Refresh.id).where(
            Refresh.user_id == uid,
            Refresh.family_id == sid,
            Refresh.revoked_at.is_(None),
            Refresh.expires_at > utc_now(),
        )
    ):
        raise HTTPException(401)
    return user, sid


def revoke(db: Session, uid: UUID, sid: UUID | None = None):
    stmt = update(Refresh).where(Refresh.user_id == uid, Refresh.revoked_at.is_(None))
    if sid:
        stmt = stmt.where(Refresh.family_id == sid, Refresh.expires_at > utc_now())
    return db.execute(stmt.values(revoked_at=utc_now())).rowcount


def lookup(db: Session, token: str):
    return db.scalar(select(Refresh).where(Refresh.token_hash == digest(token)))


def rotate(db: Session, token: str, agent: str | None):
    old = lookup(db, token)
    if not old:
        raise HTTPException(401)
    user = lock_user(db, old.user_id)
    db.refresh(old)
    check_user(user)
    now = utc_now()
    if old.expires_at <= now:
        raise HTTPException(401)
    if old.revoked_at:
        if old.rotated_at:
            active = db.scalar(
                select(Refresh.id).where(
                    Refresh.family_id == old.family_id, Refresh.revoked_at.is_(None)
                )
            )
            if active and now - old.rotated_at <= timedelta(seconds=5):
                raise HTTPException(409)
            revoke(db, user.id, old.family_id)
            raise RecordedRefusal(401)
        raise HTTPException(401)
    old.rotated_at = old.revoked_at = now
    db.flush()
    return user, issue(db, user, agent, old)


def page_for(db: Session, user: User, page: int, size: int):
    roots = (
        select(Refresh.family_id, Refresh.created_at)
        .where(Refresh.user_id == user.id, Refresh.previous_id.is_(None))
        .subquery()
    )
    active = (
        select(Refresh, roots.c.created_at)
        .join(roots, roots.c.family_id == Refresh.family_id)
        .where(
            Refresh.user_id == user.id,
            Refresh.revoked_at.is_(None),
            Refresh.expires_at > utc_now(),
        )
    )
    total = db.scalar(select(func.count()).select_from(active.subquery()))
    offset = (page - 1) * size
    if offset >= total:
        return total, []
    return total, db.execute(
        active.order_by(roots.c.created_at.desc(), Refresh.family_id)
        .offset(offset)
        .limit(size)
    ).all()
