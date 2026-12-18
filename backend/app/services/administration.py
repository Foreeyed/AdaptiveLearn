from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Course, Enrollment, User
from app.models.common import utc_now
from app.repositories.courses import paginate
from app.services import mail, registration
from app.services.assessment_results import restrict_access
from app.services.courses import audit as course_audit
from app.services.passwords import invalidate, latest
from app.services.publication import close_codes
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
    if role or status == "blocked":
        ensure_transfer(db, user, role is not None)
    if status == "blocked" and user.role == "student":
        restrict_access(db, "account_blocked", student_id=uid)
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


def ensure_transfer(db, user, changing_role):
    if user.role == "teacher" and db.scalar(
        select(Course.id)
        .where(Course.teacher_id == user.id, Course.status != "archived")
        .limit(1)
    ):
        raise HTTPException(
            409,
            "Сначала передайте дисциплины другому преподавателю или архивируйте их.",
        )
    if (
        changing_role
        and user.role == "student"
        and db.scalar(
            select(Enrollment.id)
            .join(Course)
            .where(
                Enrollment.student_id == user.id,
                Enrollment.status == "active",
                Course.status != "archived",
            )
            .limit(1)
        )
    ):
        raise HTTPException(409, "Перед сменой роли завершите активные подключения.")


def eligible_teachers(actor):
    return select(User).where(
        User.role == "teacher",
        User.status == "active",
        User.email_verified_at.is_not(None),
        User.password_hash.is_not(None),
        User.is_demo == actor.is_demo,
    )


def teachers(db, actor, params):
    return paginate(
        db,
        eligible_teachers(actor).order_by(User.last_name, User.first_name, User.id),
        params,
    )


def transfer(db, actor, cid, teacher_id):
    teacher = db.scalar(
        eligible_teachers(actor).where(User.id == teacher_id).with_for_update()
    )
    if not teacher:
        raise HTTPException(404)
    course = db.scalar(
        select(Course)
        .where(Course.id == cid, Course.is_demo == actor.is_demo)
        .with_for_update()
    )
    if not course:
        raise HTTPException(404)
    if course.status == "archived":
        raise HTTPException(409, "Архив доступен только для чтения.")
    if course.teacher_id != teacher.id:
        course_audit(
            db,
            actor,
            course,
            "course.transfer",
            {"teacher_id": course.teacher_id},
            {"teacher_id": teacher.id},
        )
        course.teacher_id = teacher.id
        close_codes(db, cid)
        db.flush()
    return course
