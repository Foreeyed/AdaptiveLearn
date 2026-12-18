from uuid import UUID

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditLog, Course, Enrollment, Topic, User
from app.models.common import utc_now
from app.repositories import courses as repo


def audit(db, user, record, action, old=None, new=None):
    db.add(
        AuditLog(
            user_id=user.id,
            action=action,
            entity_type=record.__tablename__,
            entity_id=record.id,
            old_data=jsonable_encoder(old),
            new_data=jsonable_encoder(new),
        )
    )


def require(user: User, role: str):
    if user.role != role:
        raise HTTPException(403)


def find(db: Session, user: User, cid: UUID, *, write=False, structure=False):
    if write:
        require(user, "teacher")
    elif user.role == "admin":
        raise HTTPException(403)
    query = repo.visible(user).where(Course.id == cid)
    course = db.scalar(
        query.with_for_update(of=Course, read=not write).execution_options(
            populate_existing=True
        )
    )
    if not course:
        raise HTTPException(404)
    # A revoke may have committed while the joined SELECT waited for the course.
    # Recheck the membership in a fresh READ COMMITTED snapshot under that lock.
    if user.role == "student" and not db.scalar(
        select(Enrollment.id).where(
            Enrollment.course_id == cid,
            Enrollment.student_id == user.id,
            Enrollment.status == "active",
        )
    ):
        raise HTTPException(404)
    if write and course.status == "archived":
        raise HTTPException(409, "Архив доступен только для чтения.")
    if structure and course.status == "active":
        raise HTTPException(409, "Сначала приостановите дисциплину.")
    return course


def listing(db, user, params):
    return repo.paginate(
        db, repo.visible(user).order_by(Course.created_at.desc(), Course.id), params
    )


def create(db, user, data):
    require(user, "teacher")
    course = Course(teacher_id=user.id, is_demo=user.is_demo, **data.model_dump())
    db.add(course)
    db.flush()
    audit(db, user, course, "course.create", new=data.model_dump(mode="json"))
    return course


def apply_patch(db, user, record, data, action):
    changes = {
        k: v
        for k, v in data.model_dump(exclude_unset=True).items()
        if getattr(record, k) != v
    }
    if not changes:
        return False
    old = {k: getattr(record, k) for k in changes}
    for k, v in changes.items():
        setattr(record, k, v)
    audit(db, user, record, action, old, changes)
    return True


def edit(db, user, cid, data):
    course = find(db, user, cid, write=True)
    if apply_patch(db, user, course, data, "course.update"):
        db.flush()
    return course


def statistics(db, user, cid):
    require(user, "teacher")
    find(db, user, cid)
    active, revoked = db.execute(
        select(
            func.count().filter(Enrollment.status == "active"),
            func.count().filter(Enrollment.status == "revoked"),
        ).where(Enrollment.course_id == cid)
    ).one()
    count, required = db.execute(
        select(func.count(), func.count().filter(Topic.is_required)).where(
            Topic.course_id == cid, Topic.archived_at.is_(None), Topic.is_active
        )
    ).one()
    return {
        "active_students": active,
        "revoked_students": revoked,
        "topics": count,
        "required_topics": required,
    }


def bump(course):
    course.curriculum_version += 1
    course.updated_at = utc_now()
