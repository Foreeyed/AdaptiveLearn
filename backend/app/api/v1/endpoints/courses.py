from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.api.v1.auth_common import DB, Admin, Identity, Payload
from app.api.v1.course_types import (
    CourseView,
    EditCourse,
    EditTopic,
    NewCourse,
    NewTopic,
    Page,
    Params,
    Record,
    TopicIds,
    TopicView,
)
from app.core.csrf import browser_guard
from app.services import administration, courses, curriculum, publication

router = APIRouter(tags=["courses"], dependencies=[Depends(browser_guard)])


@router.post("/courses", status_code=201, response_model=CourseView)
def create_course(db: DB, identity: Identity, data: NewCourse):
    return courses.create(db, identity[0], data)


@router.get("/courses", response_model=Page[CourseView])
def list_courses(db: DB, identity: Identity, params: Params):
    user = identity[0]
    if user.role == "admin":
        raise HTTPException(403)
    return courses.listing(db, user, params)


@router.get("/courses/{courseId}", response_model=CourseView)
def get_course(db: DB, identity: Identity, courseId: UUID):
    return courses.find(db, identity[0], courseId)


@router.patch("/courses/{courseId}", response_model=CourseView)
def edit_course(db: DB, identity: Identity, courseId: UUID, data: EditCourse):
    return courses.edit(db, identity[0], courseId, data)


@router.get("/courses/{courseId}/statistics")
def statistics(db: DB, identity: Identity, courseId: UUID) -> dict[str, int]:
    return courses.statistics(db, identity[0], courseId)


@router.post("/courses/{courseId}/topics", status_code=201, response_model=TopicView)
def add_topic(db: DB, identity: Identity, courseId: UUID, data: NewTopic):
    return curriculum.create(db, identity[0], courseId, data)


@router.get("/courses/{courseId}/topics", response_model=Page[TopicView])
def list_topics(db: DB, identity: Identity, courseId: UUID, params: Params):
    return curriculum.listing(db, identity[0], courseId, params)


@router.patch("/courses/{courseId}/topics/reorder", status_code=204)
def reorder_topics(db: DB, identity: Identity, courseId: UUID, data: TopicIds):
    curriculum.reorder(db, identity[0], courseId, data.topic_ids)


@router.get("/topics/{topicId}", response_model=TopicView)
def read_topic(db: DB, identity: Identity, topicId: UUID):
    return curriculum.get(db, identity[0], topicId)[1]


@router.patch("/topics/{topicId}", response_model=TopicView)
def edit_topic(db: DB, identity: Identity, topicId: UUID, data: EditTopic):
    return curriculum.edit(db, identity[0], topicId, data)


@router.post("/topics/{topicId}/archive", response_model=TopicView)
def archive_topic(db: DB, identity: Identity, topicId: UUID):
    return curriculum.archive(db, identity[0], topicId)


@router.get("/topics/{topicId}/prerequisites", response_model=TopicIds)
def prerequisites(db: DB, identity: Identity, topicId: UUID):
    return curriculum.prerequisites(db, identity[0], topicId)


@router.put("/topics/{topicId}/prerequisites", response_model=TopicIds)
def replace_prerequisites(db: DB, identity: Identity, topicId: UUID, data: TopicIds):
    return curriculum.replace(db, identity[0], topicId, data.topic_ids)


class Status(Payload):
    status: Literal["active", "suspended", "archived"]


class Transfer(Payload):
    teacher_id: UUID


class Teacher(Record):
    first_name: str
    last_name: str
    email: str


@router.patch("/courses/{courseId}/status", response_model=CourseView)
def change_status(db: DB, identity: Identity, courseId: UUID, data: Status):
    return publication.transition(db, identity[0], courseId, data.status)


@router.post("/courses/{courseId}/archive", response_model=CourseView)
def archive_course(db: DB, identity: Identity, courseId: UUID):
    return publication.transition(db, identity[0], courseId, "archived")


@router.get("/admin/courses", response_model=Page[CourseView])
def admin_courses(db: DB, actor: Admin, params: Params):
    return courses.listing(db, actor, params)


@router.get("/admin/teachers", response_model=Page[Teacher])
def eligible_teachers(db: DB, actor: Admin, params: Params):
    return administration.teachers(db, actor, params)


@router.post("/admin/courses/{courseId}/transfer", response_model=CourseView)
def transfer_course(db: DB, actor: Admin, courseId: UUID, data: Transfer):
    return administration.transfer(db, actor, courseId, data.teacher_id)
