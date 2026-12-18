from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, StrictBool, model_validator
from sqlalchemy import delete, select

from app.api.v1.auth_common import DB, Identity, Payload
from app.api.v1.content_types import Count
from app.api.v1.course_types import Params
from app.core.csrf import browser_guard
from app.models import TestConfig, TestTopicConfig
from app.models.common import utc_now
from app.repositories.courses import topics
from app.services import attempts, courses

router = APIRouter(tags=["tests"], dependencies=[Depends(browser_guard)])
Kind = Literal["diagnostic", "intermediate", "final"]
configs = "/courses/{courseId}/tests/configs"
base = "/tests/attempts/{attemptId}"


class Section(Payload):
    topic_id: UUID
    single_choice_count: Count
    multiple_choice_count: Count


class Settings(Payload):
    is_active: StrictBool
    time_limit_minutes: int | None = Field(
        default=None, strict=True, ge=1, le=2147483647
    )
    topics: list[Section]

    @model_validator(mode="after")
    def valid(self):
        if (
            (self.is_active and not self.topics)
            or len({s.topic_id for s in self.topics}) != len(self.topics)
            or any(
                not s.single_choice_count + s.multiple_choice_count for s in self.topics
            )
        ):
            raise ValueError("Проверьте состав тем и число вопросов.")
        return self


def config_view(db, cfg):
    if not cfg:
        raise HTTPException(404)
    return {
        "id": cfg.id,
        "course_id": cfg.course_id,
        "test_type": cfg.test_type,
        "is_active": cfg.is_active,
        "time_limit_minutes": cfg.time_limit_minutes,
        "updated_at": cfg.updated_at,
        "topics": [
            attempts.allocation(q, q.topic_id) for q in attempts.quotas(db, cfg)
        ],
    }


@router.get(configs)
def list_configs(db: DB, identity: Identity, courseId: UUID):
    courses.require(identity[0], "teacher")
    courses.find(db, identity[0], courseId)
    return [
        config_view(db, cfg)
        for cfg in db.scalars(
            select(TestConfig)
            .filter_by(course_id=courseId)
            .order_by(TestConfig.test_type)
        )
    ]


@router.get(configs + "/{type}")
def read_config(db: DB, identity: Identity, courseId: UUID, type: Kind):
    courses.require(identity[0], "teacher")
    courses.find(db, identity[0], courseId)
    return config_view(
        db, db.scalar(select(TestConfig).filter_by(course_id=courseId, test_type=type))
    )


@router.put(configs + "/{type}")
def put_config(db: DB, identity: Identity, courseId: UUID, type: Kind, data: Settings):
    user = identity[0]
    course = courses.find(db, user, courseId, write=True, structure=True)
    if {s.topic_id for s in data.topics} - {t.id for t in db.scalars(topics(courseId))}:
        raise HTTPException(422, "Недоступная тема.")
    cfg = db.scalar(select(TestConfig).filter_by(course_id=courseId, test_type=type))
    old = config_view(db, cfg) if cfg else None
    if not cfg:
        cfg = TestConfig(course_id=courseId, test_type=type)
        db.add(cfg)
    else:
        db.execute(delete(TestTopicConfig).filter_by(test_config_id=cfg.id))
    cfg.is_active = data.is_active
    cfg.time_limit_minutes = data.time_limit_minutes
    cfg.updated_at = utc_now()
    courses.bump(course)
    db.flush()
    db.add_all(
        TestTopicConfig(
            course_id=courseId, test_config_id=cfg.id, test_type=type, **s.model_dump()
        )
        for s in data.topics
    )
    db.flush()
    view = config_view(db, cfg)
    courses.audit(db, user, cfg, "test.configure", old, view)
    return view


class Start(Payload):
    course_id: UUID
    test_type: Kind
    topic_id: UUID | None = None

    @model_validator(mode="after")
    def context(self):
        if (self.test_type == "intermediate") != (self.topic_id is not None):
            raise ValueError("Тема нужна только для промежуточного теста.")
        return self


class Choice(Payload):
    selected_option_ids: list[UUID]


@router.post("/tests/start", status_code=201)
def start(db: DB, identity: Identity, data: Start):
    return attempts.start(
        db, identity[0], data.test_type, data.course_id, data.topic_id
    )


@router.post("/tasks/{taskId}/auto-attempts/start", status_code=201)
def start_auto(db: DB, identity: Identity, taskId: UUID):
    return attempts.start(db, identity[0], "auto_test", task_id=taskId)


@router.get("/tests/attempts")
def listing(
    db: DB,
    identity: Identity,
    params: Params,
    course_id: UUID | None = None,
    test_type: Kind | Literal["auto_test"] | None = None,
    status: Literal["in_progress", "cancelled", "submitted", "expired"] | None = None,
):
    return attempts.listing(
        db, identity[0], params, course_id=course_id, test_type=test_type, status=status
    )


@router.put(base + "/answers/{questionId}")
def save(db: DB, identity: Identity, attemptId: UUID, questionId: UUID, data: Choice):
    return attempts.operate(
        db, identity[0], attemptId, "save", questionId, data.selected_option_ids
    )


@router.get(base + "")
def get_attempt(db: DB, identity: Identity, attemptId: UUID):
    return attempts.operate(db, identity[0], attemptId, "get")


@router.get(base + "/status")
def status_attempt(db: DB, identity: Identity, attemptId: UUID):
    return attempts.operate(db, identity[0], attemptId, "status")


@router.post(base + "/resume")
def resume_attempt(db: DB, identity: Identity, attemptId: UUID):
    return attempts.operate(db, identity[0], attemptId, "resume")


@router.post(base + "/submit")
def submit_attempt(db: DB, identity: Identity, attemptId: UUID):
    return attempts.operate(db, identity[0], attemptId, "submit")


@router.post(base + "/cancel")
def cancel_attempt(db: DB, identity: Identity, attemptId: UUID):
    return attempts.operate(db, identity[0], attemptId, "cancel")


@router.get(base + "/result")
def result_attempt(db: DB, identity: Identity, attemptId: UUID):
    return attempts.operate(db, identity[0], attemptId, "result")
