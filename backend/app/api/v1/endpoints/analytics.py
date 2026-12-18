from fractions import Fraction
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.api.v1 import report_types as types
from app.api.v1.auth_common import DB, Identity
from app.api.v1.course_types import Page, Params
from app.core.csrf import browser_guard
from app.models import Attempt, Course, Enrollment, Topic, User
from app.repositories.courses import paginate, topics
from app.services import analytics as reports
from app.services import courses
from app.services.learning import percentage

router = APIRouter(
    responses=types.errors,
    prefix="/analytics",
    tags=["analytics"],
    dependencies=[Depends(browser_guard)],
)
course_path = "/courses/{courseId}"
student_path = "/students/{studentId}"


@router.get("/student/overview", response_model=Page[types.Overview])
def overview(db: DB, identity: Identity, params: Params):
    user = identity[0]
    courses.require(user, "student")
    query = (
        select(Course.id, Course.title, Enrollment.id)
        .join(Enrollment)
        .where(
            Course.is_demo == user.is_demo,
            Course.status == "active",
            Enrollment.status == "active",
            Enrollment.student_id == user.id,
        )
        .order_by(Course.title, Course.id)
    )
    page = paginate(db, query, params, lambda *row: row)
    page["data"] = reports.overview(db, page["data"])
    return page


def owned(db, user, cid):
    courses.require(user, "teacher")
    return courses.find(db, user, cid)


@router.get(course_path, response_model=types.CourseReport)
def summary(courseId: UUID, db: DB, identity: Identity):
    course = owned(db, identity[0], courseId)
    ids = list(db.scalars(reports.members(course)))
    syllabus = list(db.scalars(topics(courseId)))
    values = reports.scores(db, ids)
    required = {t.id for t in syllabus if t.is_required}
    mastered = sum(
        rank == "high"
        for results in values.values()
        for tid, (_, rank) in results.items()
        if tid in required
    )
    return {
        "students": len(ids),
        "assessed": len(values),
        "progress_percent": percentage(Fraction(mastered, len(ids) * len(required)))
        if ids and required
        else None,
        "average_score": reports.average(
            [ratio for results in values.values() for ratio, _ in results.values()]
        ),
    }


@router.get(course_path + "/students", response_model=Page[types.StudentReport])
def students(courseId: UUID, db: DB, identity: Identity, params: Params):
    course = owned(db, identity[0], courseId)
    page = paginate(db, reports.members(course), params, lambda *row: row)
    values = reports.scores(db, [r[0] for r in page["data"]])
    page["data"] = reports.by_student(
        page["data"], list(db.scalars(topics(courseId))), values
    )
    return page


@router.get(course_path + "/topics", response_model=Page[types.TopicReport])
def breakdown(courseId: UUID, db: DB, identity: Identity, params: Params):
    course = owned(db, identity[0], courseId)
    page = paginate(db, topics(courseId), params)
    values = reports.scores(
        db,
        reports.members(course)
        .with_only_columns(Enrollment.id, maintain_column_froms=True)
        .order_by(None),
        [t.id for t in page["data"]],
    )
    page["data"] = reports.by_topic(page["data"], values)
    return page


def member(db, user, cid, sid):
    if user.role == "student" and user.id != sid:
        raise HTTPException(404)
    course = courses.find(db, user, cid)
    row = db.execute(reports.members(course).where(User.id == sid)).one_or_none()
    if not row:
        raise HTTPException(404)
    return row


@router.get(student_path, response_model=types.Detail)
def detail(studentId: UUID, course_id: UUID, db: DB, identity: Identity):
    row = member(db, identity[0], course_id, studentId)
    syllabus = list(db.scalars(topics(course_id)))
    values = reports.scores(db, [row[0]])
    result = reports.by_student([row], syllabus, values)[0]
    results = values[row[0]]
    result["topics"] = [
        {
            "topic_id": t.id,
            "title": t.title,
            "is_required": t.is_required,
            "score": percentage(results[t.id][0]) if t.id in results else None,
            "level": results[t.id][1] if t.id in results else None,
        }
        for t in syllabus
    ]
    return result


@router.get(student_path + "/history", response_model=Page[types.HistoryEntry])
def history(
    studentId: UUID, course_id: UUID, db: DB, identity: Identity, params: Params
):
    eid = member(db, identity[0], course_id, studentId)[0]
    query = (
        select(
            Attempt.id,
            Attempt.test_type,
            Attempt.status,
            Attempt.started_at,
            Attempt.finished_at,
            Attempt.correct_count,
            Attempt.total_questions,
            Attempt.score_percent,
            Topic.title.label("topic"),
        )
        .outerjoin(Topic, Topic.id == Attempt.topic_id)
        .where(Attempt.enrollment_id == eid)
        .order_by(Attempt.started_at.desc(), Attempt.id.desc())
    )
    return paginate(
        db,
        query,
        params,
        lambda *row: dict(zip(query.selected_columns.keys(), row, strict=True)),
    )
