from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, User
from app.models.common import utc_now
from app.services import mail, registration
from app.services.passwords import invalidate, latest
from app.services.sessions import revoke


def target(db: Session, uid: UUID):
    user = db.get(User, uid, with_for_update=True, populate_existing=True)
    if not user:
        raise HTTPException(404)
    return user


def audit(db, actor, user, action, old=None):
    db.add(
        AuditLog(
            user_id=actor.id,
            action=action,
            entity_type="user",
            entity_id=user.id,
            old_data=old,
            new_data={"role": user.role, "status": user.status},
        )
    )


def invite(db, actor, data, tasks):
    user = registration.register(db, data, tasks, teacher=True)
    audit(db, actor, user, "teacher.invite")
    return user


def resend(db, actor, uid, tasks):
    user = target(db, uid)
    if user.role != "teacher" or user.password_hash or user.status != "active":
        raise HTTPException(409)
    mail.check_mail()
    registration.deliver(db, user, "set_password", tasks)
    audit(db, actor, user, "teacher.resend")


def change(db: Session, actor: User, uid: UUID, *, role=None, status=None):
    user = target(db, uid)
    if user.id == actor.id and (role is not None or status == "blocked"):
        raise HTTPException(409)
    if role == user.role or status == user.status:
        return user
    if role and (not user.password_hash or not user.email_verified_at):
        raise HTTPException(409)
    if (
        user.role == "admin"
        and user.status == "active"
        and (role or status == "blocked")
    ):
        another = db.scalar(
            select(User.id)
            .where(User.id != uid, User.role == "admin", User.status == "active")
            .limit(1)
        )
        if not another:
            raise HTTPException(409)
    old = {"role": user.role, "status": user.status}
    if role:
        user.role = role
    else:
        user.status = status
    if role or status == "blocked":
        revoke(db, uid)
        invalidate(latest(db, uid), utc_now())
    audit(db, actor, user, "user.role" if role else f"user.{status}", old)
    return user
