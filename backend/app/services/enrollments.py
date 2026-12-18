import hmac
import secrets
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Completion, Course, Enrollment, Invitation, Notification, User
from app.models.common import utc_now
from app.repositories.courses import paginate
from app.services.assessment_results import restrict_access
from app.services.courses import audit, find, require
from app.services.login import counter
from app.services.sessions import RecordedRefusal, key

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def fingerprint(code: str) -> bytes:
    return hmac.digest(key("invitation"), code.strip().upper().encode(), "sha256")


def codes(db, user, cid, params):
    require(user, "teacher")
    find(db, user, cid)
    return paginate(
        db,
        select(Invitation)
        .where(Invitation.course_id == cid)
        .order_by(Invitation.created_at.desc(), Invitation.id),
        params,
    )


def deactivate(db, user, cid, code_id):
    find(db, user, cid, write=True)
    row = db.scalar(
        select(Invitation)
        .where(Invitation.course_id == cid, Invitation.id == code_id)
        .with_for_update()
    )
    if not row:
        raise HTTPException(404)
    if row.is_active:
        row.is_active = False
        audit(
            db, user, row, "invitation.close", {"is_active": True}, {"is_active": False}
        )
    return row


def issue(db, user, cid, data, previous=None):
    course = find(db, user, cid, write=True)
    if course.status != "active":
        raise HTTPException(409, "Сначала активируйте дисциплину.")
    if previous:
        deactivate(db, user, cid, previous)
    now = utc_now()
    if data.expires_at <= now:
        raise HTTPException(422, "Укажите будущую дату.")
    code = "".join(secrets.choice(ALPHABET) for _ in range(12))
    row = Invitation(
        course_id=cid, code_hash=fingerprint(code), created_at=now, **data.model_dump()
    )
    db.add(row)
    db.flush()
    audit(
        db,
        user,
        row,
        "invitation.issue",
        new={"course_id": cid, "previous_id": previous, **data.model_dump()},
    )
    return row, code


def completed(db, row):
    return db.scalar(select(Completion.completed_at).filter_by(enrollment_id=row.id))


def view(row, course, completed_at):
    return {
        "id": row.id,
        "course_id": row.course_id,
        "course_title": course.title,
        "course_status": course.status,
        "self_left": row.revoked_by == row.student_id,
        "student_id": row.student_id,
        "status": row.status,
        "joined_at": row.joined_at,
        "completed_at": completed_at,
        "revoked_at": row.revoked_at,
        "rejoin_allowed_at": row.rejoin_allowed_at,
    }


def member(row, student, course, completed_at):
    return view(row, course, completed_at) | {
        "first_name": student.first_name,
        "last_name": student.last_name,
        "email": student.email,
    }


def state(row):
    return {
        "status": row.status,
        "revoked_at": row.revoked_at,
        "revoked_by": row.revoked_by,
        "rejoin_allowed_at": row.rejoin_allowed_at,
    }


def join(db: Session, user: User, code: str):
    require(user, "student")
    limit = counter(db, "join", str(user.id))

    def deny():
        limit.failures += 1
        raise RecordedRefusal(400, "Код недействителен или подключение недоступно.")

    hashed = fingerprint(code)
    cid = db.scalar(select(Invitation.course_id).where(Invitation.code_hash == hashed))
    if not cid:
        deny()
    course = db.get(Course, cid, with_for_update=True, populate_existing=True)
    if course.status != "active" or course.is_demo != user.is_demo:
        deny()
    invitation = db.scalar(
        select(Invitation)
        .where(Invitation.code_hash == hashed)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not invitation.is_active or invitation.expires_at <= utc_now():
        deny()
    row = db.scalar(
        select(Enrollment)
        .where(Enrollment.course_id == cid, Enrollment.student_id == user.id)
        .with_for_update()
    )
    if row and row.status == "active":
        return view(row, course, completed(db, row))
    if invitation.uses_count >= invitation.max_uses:
        deny()
    old = None
    if row:
        if row.revoked_by != user.id and not row.rejoin_allowed_at:
            deny()
        old = state(row)
        row.revoked_at = row.revoked_by = row.rejoin_allowed_at = None
        row.status = "active"
    else:
        row = Enrollment(course_id=cid, student_id=user.id)
        db.add(row)
    invitation.uses_count += 1
    db.flush()
    audit(
        db,
        user,
        row,
        "enrollment.rejoin" if old else "enrollment.join",
        old,
        state(row) | {"invitation_id": invitation.id, "course_id": cid},
    )
    return view(row, course, completed(db, row))


def own(db, user, params=None, eid=None):
    require(user, "student")
    query = (
        select(Enrollment, Course, Completion.completed_at)
        .join(Course, Course.id == Enrollment.course_id)
        .outerjoin(Completion, Completion.enrollment_id == Enrollment.id)
        .where(
            Enrollment.student_id == user.id,
            Course.status != "draft",
            Course.is_demo == user.is_demo,
        )
    )
    if eid:
        result = db.execute(query.where(Enrollment.id == eid)).one_or_none()
        if not result:
            raise HTTPException(404)
        return view(*result)
    return paginate(
        db, query.order_by(Enrollment.joined_at.desc(), Enrollment.id), params, view
    )


def roster(db, user, cid, params=None, student_id=None):
    require(user, "teacher")
    course = find(db, user, cid)
    query = (
        select(Enrollment, User, Completion.completed_at)
        .join(User, User.id == Enrollment.student_id)
        .outerjoin(Completion, Completion.enrollment_id == Enrollment.id)
        .where(Enrollment.course_id == cid)
    )
    if student_id:
        result = db.execute(
            query.where(Enrollment.student_id == student_id)
        ).one_or_none()
        if not result:
            raise HTTPException(404)
        return member(result[0], result[1], course, result[2])
    return paginate(
        db,
        query.order_by(User.last_name, User.first_name, User.id),
        params,
        lambda r, u, date: member(r, u, course, date),
    )


def revoke(db, user, row, action):
    old = state(row)
    restrict_access(
        db,
        "student_left" if action == "enrollment.leave" else "access_revoked",
        id=row.id,
    )
    row.status = "revoked"
    row.revoked_by = user.id
    row.revoked_at = utc_now()
    row.rejoin_allowed_at = None
    audit(db, user, row, action, old, state(row))


def leave(db, user, eid: UUID):
    require(user, "student")
    cid = db.scalar(
        select(Enrollment.course_id).where(
            Enrollment.student_id == user.id, Enrollment.id == eid
        )
    )
    if not cid:
        raise HTTPException(404)
    course = db.get(Course, cid, with_for_update=True)
    row = db.get(Enrollment, eid, with_for_update=True, populate_existing=True)
    if course.status in {"draft", "archived"} or row.status != "active":
        raise HTTPException(409)
    revoke(db, user, row, "enrollment.leave")


def manage(db, user, cid, student_id, status):
    course = find(db, user, cid, write=True)
    row = db.scalar(
        select(Enrollment)
        .where(Enrollment.course_id == cid, Enrollment.student_id == student_id)
        .with_for_update()
    )
    if not row:
        raise HTTPException(404)
    previous = state(row)
    if status == "rejoin_allowed":
        if row.status != "revoked" or row.revoked_by == student_id:
            raise HTTPException(
                409, "Разрешение нужно только после отзыва преподавателем."
            )
        if not row.rejoin_allowed_at:
            old = state(row)
            row.rejoin_allowed_at = utc_now()
            audit(db, user, row, "enrollment.allow", old, state(row))
    elif (
        row.status == "active" or row.revoked_by == student_id or row.rejoin_allowed_at
    ):
        revoke(db, user, row, "enrollment.revoke")
    if previous != state(row):
        db.add(
            Notification(
                user_id=student_id,
                notification_type="access_changed",
                title=course.title,
                message="Можно снова подключиться по коду."
                if row.rejoin_allowed_at
                else "Преподаватель отозвал доступ к дисциплине.",
            )
        )
    return member(row, db.get(User, student_id), course, completed(db, row))
