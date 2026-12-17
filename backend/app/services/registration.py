import secrets
from datetime import timedelta

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import EmailVerificationToken as Link
from app.models import User
from app.models.common import utc_now
from app.services import mail
from app.services.sessions import digest, lock_user


def deliver(db: Session, user: User, purpose: str, tasks: BackgroundTasks):
    now = utc_now()
    previous = db.scalar(
        select(Link)
        .where(Link.user_id == user.id, Link.purpose == purpose)
        .order_by(Link.created_at.desc())
        .limit(1)
    )
    if previous:
        if now - previous.created_at < timedelta(minutes=1):
            return
        if not previous.used_at and previous.expires_at > now:
            previous.used_at = now
    token = secrets.token_urlsafe(32)
    db.add(
        Link(
            user_id=user.id,
            purpose=purpose,
            token_hash=digest(token),
            created_at=now,
            expires_at=now + timedelta(hours=24),
        )
    )
    tasks.add_task(mail.send, user.email, purpose, token)


def register(db: Session, data, tasks: BackgroundTasks, teacher=False):
    mail.check_mail()
    hashed = None if teacher else hash_password(data.password)
    stmt = (
        insert(User)
        .values(
            email=data.email,
            first_name=data.first_name,
            last_name=data.last_name,
            role="teacher" if teacher else "student",
            password_hash=hashed,
        )
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User)
    )
    user = db.scalar(stmt)
    if user:
        deliver(db, user, "set_password" if teacher else "verify_email", tasks)
    elif teacher:
        raise HTTPException(409)
    return user


def resend(db: Session, email: str, tasks: BackgroundTasks):
    mail.check_mail()
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    if (
        user
        and user.status == "active"
        and not user.email_verified_at
        and user.password_hash
    ):
        deliver(db, user, "verify_email", tasks)


def consume(db: Session, token: str, password: str | None = None):
    purpose = "set_password" if password else "verify_email"
    link = db.scalar(
        select(Link).where(Link.token_hash == digest(token), Link.purpose == purpose)
    )
    if not link:
        raise HTTPException(400)
    user = lock_user(db, link.user_id)
    db.refresh(link)
    now = utc_now()
    if (
        link.used_at
        or now >= link.expires_at
        or user.status != "active"
        or user.email_verified_at
    ):
        raise HTTPException(400)
    if password:
        if user.role != "teacher" or user.password_hash:
            raise HTTPException(400)
        user.password_hash = hash_password(password)
    elif not user.password_hash:
        raise HTTPException(400)
    link.used_at = user.email_verified_at = now
