from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import AuditLog, User
from app.services import mail, registration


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
