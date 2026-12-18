from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import select

from app.api.v1.auth_common import DB, Identity, Payload
from app.api.v1.course_types import Params
from app.core.csrf import browser_guard
from app.models import Assignment, Enrollment, PlanItem, PlanLog
from app.models.common import utc_now
from app.repositories.courses import paginate
from app.services import courses, curriculum, exams, learning
from app.services.assessment_results import open_attempts
from app.services.content import enrollment
from app.services.sessions import RecordedRefusal

router = APIRouter(tags=["learning"], dependencies=[Depends(browser_guard)])
items = "/learning/plan-items/{itemId}"
assignments = "/learning/assignments/{assignmentId}"
topics = "/learning/topics/{topicId}"


class Reason(Payload):
    reason: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]+$"
        ),
    ]


class Change(Reason):
    priority: Literal["high", "medium", "low"] | None = None
    position: int | None = Field(default=None, ge=1, strict=True)

    @model_validator(mode="after")
    def fields(self):
        if self.priority is None and self.position is None:
            raise ValueError("Укажите приоритет или позицию.")
        return self


class Assign(Reason):
    assignment_type: Literal["material", "task"]
    target_id: UUID


def load(db, user, cid, student_id=None):
    if user.role == "student":
        if student_id and student_id != user.id:
            raise HTTPException(404)
        student_id = user.id
    else:
        courses.require(user, "teacher")
        if not student_id:
            raise HTTPException(422, "Укажите студента.")
    course = courses.find(db, user, cid)
    if course.status != "active":
        raise HTTPException(409, "Нужна активная дисциплина.")
    member = enrollment(db, cid, student_id)
    open_attempts(db, member.id)
    return learning.sync_plan(db, course, member)


@router.get("/courses/{courseId}/learning-plan")
def plan(db: DB, identity: Identity, courseId: UUID, student_id: UUID | None = None):
    current = load(db, identity[0], courseId, student_id)
    admission, reason, done = exams.readiness(current)
    exam = {
        "exam_available": bool(admission),
        "exam_reason": reason,
        "completion": done,
        "exam_threshold": current.course.exam_threshold if current else None,
    }
    if not current:
        return {
            **exam,
            "diagnostic_required": True,
            "items": [],
            "recommendations": [],
            "progress_percent": None,
            "average_score": None,
        }
    return current.summary() | exam


def study(db, user, tid, action=None):
    courses.require(user, "student")
    course, _ = curriculum.get(db, user, tid)
    current = load(db, user, course.id)
    if not current:
        raise RecordedRefusal(409, "Пройдите диагностику.")
    item = current.items[tid]
    if action:
        if current.blocked(tid):
            raise RecordedRefusal(403, "Сначала освойте предыдущие темы.")
        if action == "review" and not item.mastered_at:
            raise RecordedRefusal(409, "Тема ещё не освоена.")
        current.begin(item, user.id)
    return current.view(item)


@router.get(topics + "/status")
def status(db: DB, identity: Identity, topicId: UUID):
    return study(db, identity[0], topicId)


@router.post(topics + "/start")
def start(db: DB, identity: Identity, topicId: UUID):
    return study(db, identity[0], topicId, "start")


@router.post(topics + "/review")
def review(db: DB, identity: Identity, topicId: UUID):
    return study(db, identity[0], topicId, "review")


@router.get("/learning/recommendations")
def recommendations(db: DB, identity: Identity, course_id: UUID, params: Params):
    user = identity[0]
    courses.require(user, "student")
    current = load(db, user, course_id)
    rows = []
    if current:
        data = current.summary()
        by_topic = {r["topic_id"]: r for r in data["items"]}
        rows = [by_topic[k] for k in data["recommendations"]]
    size = params.page_size
    offset = (params.page - 1) * size
    return {
        "data": rows[offset : offset + size],
        "pagination": {
            "page": params.page,
            "page_size": size,
            "total": len(rows),
            "total_pages": (len(rows) + size - 1) // size,
        },
    }


@router.get("/learning/history")
def history(
    db: DB,
    identity: Identity,
    course_id: UUID,
    params: Params,
    student_id: UUID | None = None,
):
    current = load(db, identity[0], course_id, student_id)
    query = (
        select(PlanLog)
        .filter_by(learning_plan_id=current.plan.id if current else None)
        .order_by(PlanLog.created_at.desc(), PlanLog.id)
    )
    return paginate(db, query, params)


def owned(db, user, key, *, allow_locked=False):
    courses.require(user, "teacher")
    ref = db.execute(
        select(PlanItem.course_id, Enrollment.student_id, PlanItem.topic_id)
        .join(Enrollment, Enrollment.id == PlanItem.enrollment_id)
        .where(PlanItem.id == key)
    ).first()
    if not ref:
        raise HTTPException(404)
    current = load(db, user, ref.course_id, ref.student_id)
    item = current.items.get(ref.topic_id) if current else None
    if not item or item.id != key:
        raise RecordedRefusal(404)
    if not allow_locked and current.blocked(item.topic_id):
        raise RecordedRefusal(409, "Тема пока заблокирована.")
    return current, item


@router.patch(items)
def edit(db: DB, identity: Identity, itemId: UUID, data: Change):
    user = identity[0]
    current, item = owned(db, user, itemId)
    ordered = sorted(current.items.values(), key=lambda i: i.position)
    if data.position and (
        data.position > len(ordered)
        or current.blocked(ordered[data.position - 1].topic_id)
    ):
        raise RecordedRefusal(409, "Выберите позицию доступной темы.")
    if data.priority and data.priority != item.priority:
        current.log(
            item,
            "priority",
            data.reason,
            {"priority": data.priority},
            {"priority": item.priority},
            user.id,
        )
        item.priority = data.priority
    if data.position and data.position != item.position:
        movable = [i for i in ordered if not current.blocked(i.topic_id)]
        slots = [i.position for i in movable]
        movable.remove(item)
        movable.insert(slots.index(data.position), item)
        for row, pos in zip(movable, slots, strict=True):
            if row.position != pos:
                current.log(
                    row,
                    "reorder",
                    data.reason,
                    {"position": pos},
                    {"position": row.position},
                    user.id,
                )
                row.position = pos
    return current.view(item)


@router.post(items + "/review")
def request_review(db: DB, identity: Identity, itemId: UUID, data: Reason):
    user = identity[0]
    current, item = owned(db, user, itemId)
    current.log(
        item, "review_request", data.reason, {"topic_id": item.topic_id}, actor=user.id
    )
    current.requests[item.id] = (data.reason, utc_now())
    current.notify(item, "review_request", data.reason)
    return current.view(item)


@router.post(items + "/assignments", status_code=201)
def assign(db: DB, identity: Identity, itemId: UUID, data: Assign):
    user = identity[0]
    current, item = owned(db, user, itemId)
    current.assign(item, data.assignment_type, data.target_id, data.reason, user.id)
    return current.view(item)


def remove(db, user, key, data):
    courses.require(user, "teacher")
    item_id = db.scalar(select(Assignment.plan_item_id).filter_by(id=key))
    if not item_id:
        raise HTTPException(404)
    current, item = owned(db, user, item_id, allow_locked=not isinstance(data, Assign))
    row = next((r for r in current.active if r.id == key), None)
    if not row or row.source != "teacher":
        raise RecordedRefusal(409, "Нужно действующее ручное назначение.")
    current.close(row, data.reason, user.id)
    if isinstance(data, Assign):
        current.assign(item, data.assignment_type, data.target_id, data.reason, user.id)
    return current.view(item)


@router.patch(assignments)
def replace(db: DB, identity: Identity, assignmentId: UUID, data: Assign):
    return remove(db, identity[0], assignmentId, data)


@router.post(assignments + "/cancel")
def cancel(db: DB, identity: Identity, assignmentId: UUID, data: Reason):
    return remove(db, identity[0], assignmentId, data)
