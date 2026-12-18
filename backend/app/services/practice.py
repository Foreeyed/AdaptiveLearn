"""Append-only student answers and single-decision reviews."""

from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import select

from app.models import Enrollment, Notification, Review, Submission, Task, User
from app.models.common import utc_now
from app.repositories.courses import paginate
from app.services.content import columns, enrollment, item
from app.services.courses import audit, find, require
from app.services.learning import complete


def versions():
    return (
        select(Submission, Task.title, User.id, User.first_name, User.last_name)
        .join(Task, Task.id == Submission.task_id)
        .join(Enrollment, Enrollment.id == Submission.enrollment_id)
        .join(User, User.id == Enrollment.student_id)
        .order_by(
            Submission.submitted_at.desc(),
            Submission.submission_number.desc(),
            Submission.id,
        )
    )


def present(row, title, student_id, first, last):
    return columns(row) | {
        "task_title": title,
        "student_id": student_id,
        "student_name": f"{last} {first}",
        "reviews": [],
    }


def attach(db, rows):
    reviews = defaultdict(list)
    if rows:
        for review in db.scalars(
            select(Review)
            .where(Review.submission_id.in_([r["id"] for r in rows]))
            .order_by(Review.created_at)
        ):
            reviews[review.submission_id].append(review)
        for row in rows:
            row["reviews"] = reviews[row["id"]]


def version(db, row):
    db.flush()
    result = present(*db.execute(versions().where(Submission.id == row.id)).one())
    attach(db, [result])
    return result


def listing(db, user, params, *, cid=None, tid=None, status=None):
    if tid:
        require(user, "student")
        course, _ = item(db, user, Task, tid, history=True)
        member = enrollment(db, course.id, user.id)
        query = versions().where(
            Submission.task_id == tid, Submission.enrollment_id == member.id
        )
    else:
        require(user, "teacher")
        find(db, user, cid)
        query = versions().where(Submission.course_id == cid)
        if status:
            query = query.where(Submission.status == status)
    page = paginate(db, query, params, present)
    attach(db, page["data"])
    return page


def latest(db, tid, eid):
    return db.scalar(
        select(Submission)
        .filter_by(task_id=tid, enrollment_id=eid)
        .order_by(Submission.submission_number.desc())
        .limit(1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def submit(db, user, data, tid=None, previous=None):
    require(user, "student")
    if previous:
        tid = db.scalar(select(Submission.task_id).filter_by(id=previous))
        if not tid:
            raise HTTPException(404)
    course, task = item(db, user, Task, tid)
    member = enrollment(db, course.id, user.id)
    last = latest(db, tid, member.id)
    if previous:
        if not last or last.id != previous:
            raise HTTPException(404)
        if last.status != "revision_requested":
            raise HTTPException(409)
    fields = data.model_dump()
    done = task.task_type == "self_assessment"
    if task.task_type == "auto_test" or done != ("submission_data" in fields):
        raise HTTPException(422, "Неверный формат ответа для этого задания.")
    if last and not previous:
        if done:
            return version(db, last)
        raise HTTPException(
            409, "Новая версия доступна только после возврата на доработку."
        )
    now = utc_now()
    row = Submission(
        task_id=tid,
        course_id=course.id,
        enrollment_id=member.id,
        task_type=task.task_type,
        submission_number=last.submission_number + 1 if last else 1,
        status="completed" if done else "submitted",
        submitted_at=now,
        completed_at=now if done else None,
        **fields,
    )
    db.add(row)
    if done:
        complete(db, member, "task", tid)
    return version(db, row)


def review(db, user, sid, data):
    require(user, "teacher")
    ref = db.execute(
        select(Submission.task_id, Submission.enrollment_id).filter_by(id=sid)
    ).first()
    if not ref:
        raise HTTPException(404)
    course, task = item(db, user, Task, ref.task_id)
    if course.status != "active" or task.archived_at or not task.is_active:
        raise HTTPException(409)
    member = db.scalar(
        select(Enrollment)
        .filter_by(id=ref.enrollment_id, status="active")
        .with_for_update()
    )
    if not member:
        raise HTTPException(409)
    row = latest(db, task.id, member.id)
    if (
        not row
        or row.id != sid
        or row.status != "submitted"
        or row.task_type != "text_answer"
    ):
        raise HTTPException(409, "Работа уже проверена.")
    decision = Review(submission_id=sid, reviewer_id=user.id, **data.model_dump())
    db.add(decision)
    if data.review_status == "accepted":
        row.status = "completed"
        row.completed_at = utc_now()
        complete(db, member, "task", task.id)
    else:
        row.status = "revision_requested"
    db.add(
        Notification(
            user_id=member.student_id,
            notification_type="submission_review",
            title=f"{course.title} · {task.title}",
            message="Работа принята."
            if row.status == "completed"
            else "Преподаватель вернул работу на доработку.",
        )
    )
    audit(db, user, row, "submission.review", new={"status": row.status})
    return version(db, row)


def detail(db, user, sid):
    cid = db.scalar(select(Submission.course_id).filter_by(id=sid))
    if not cid:
        raise HTTPException(404)
    find(db, user, cid)
    query = versions().where(Submission.id == sid)
    if user.role == "student":
        query = query.where(
            Enrollment.student_id == user.id, Enrollment.status == "active"
        )
    row = db.execute(query).one_or_none()
    if not row:
        raise HTTPException(404)
    result = present(*row)
    attach(db, [result])
    return result
