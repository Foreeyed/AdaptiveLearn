from datetime import datetime
from decimal import Decimal
from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID

from fastapi import Depends, Query
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.api.v1.auth_common import Payload
from app.api.v1.endpoints.users import Pagination

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    data: list[T]
    pagination: Pagination


class Paging:
    def __init__(
        self, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)
    ):
        self.page = page
        self.page_size = page_size


Params = Annotated[Paging, Depends()]
Title = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]+$"
    ),
]
Description = Annotated[str, StringConstraints(max_length=5000, pattern=r"^[^\x00]*$")]
Mastery = Annotated[Decimal, Field(ge=50, le=100, decimal_places=2)]
Exam = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]


class Changes(Payload):
    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set or any(
            getattr(self, k) is None and k != "description"
            for k in self.model_fields_set
        ):
            raise ValueError("Укажите изменяемые поля.")
        return self


class NewCourse(Payload):
    title: Title
    description: Description | None = None
    mastery_threshold: Mastery = Decimal(80)
    exam_threshold: Exam = Decimal(70)


class EditCourse(Changes):
    title: Title | None = None
    description: Description | None = None
    mastery_threshold: Mastery | None = None
    exam_threshold: Exam | None = None


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class CourseView(Record):
    teacher_id: UUID
    title: str
    description: str | None
    status: Literal["draft", "active", "suspended", "archived"]
    mastery_threshold: Decimal
    exam_threshold: Decimal
    curriculum_version: int
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None


class NewTopic(Payload):
    title: Title
    description: Description | None = None
    is_required: bool = True


class EditTopic(Changes):
    title: Title | None = None
    description: Description | None = None
    is_required: bool | None = None


class TopicView(Record):
    course_id: UUID
    title: str
    description: str | None
    position: int
    is_required: bool
    is_active: bool
    archived_at: datetime | None


class TopicIds(Payload):
    topic_ids: list[UUID]

    @field_validator("topic_ids")
    @classmethod
    def unique(cls, ids):
        if len(set(ids)) != len(ids):
            raise ValueError("Темы не должны повторяться.")
        return ids
