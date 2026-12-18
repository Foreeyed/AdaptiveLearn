from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    model_validator,
)

from app.api.v1.auth_common import Payload
from app.api.v1.course_types import Changes, Exam, Record, Title
from app.core.markdown import external, markdown

Tier = Literal["core", "basic", "practice", "extended"]
Kind = Literal["self_assessment", "text_answer", "auto_test"]
Status = Literal["submitted", "completed", "revision_requested"]


def nonempty(value: str) -> str:
    if not value.strip():
        raise ValueError("Текст не может быть пустым.")
    return value


Body = Annotated[
    str,
    StringConstraints(min_length=1, max_length=50000, pattern=r"^[^\x00]*$"),
    AfterValidator(nonempty),
]
Markdown = Annotated[Body, AfterValidator(markdown)]
Count = Annotated[int, Field(strict=True, ge=0, le=2147483647)]


class LinkInput(Payload):
    title: Title
    url: Annotated[str, Field(max_length=2083), AfterValidator(external)]


class LinkView(Record):
    title: str
    url: str
    position: int


class NewMaterial(Payload):
    title: Title
    tier: Tier = "core"
    content: Markdown


class MaterialEdit(Changes):
    title: Title | None = None
    tier: Tier | None = None
    content: Markdown | None = None


class Order(Payload):
    material_ids: list[UUID]


class Progress(Payload):
    is_completed: StrictBool


class ReadView(BaseModel):
    is_completed: bool
    completed_at: datetime | None


class ContentView(Record):
    topic_id: UUID
    title: str
    tier: Tier
    position: int
    is_active: bool
    archived_at: datetime | None


class MaterialView(ContentView):
    content: str
    links: list[LinkView]


class ConfigInput(Payload):
    model_config = ConfigDict(from_attributes=True)
    single_choice_count: Count
    multiple_choice_count: Count
    time_limit_minutes: (
        Annotated[int, Field(strict=True, gt=0, le=2147483647)] | None
    ) = None

    @model_validator(mode="after")
    def positive(self):
        if not self.single_choice_count + self.multiple_choice_count:
            raise ValueError("Добавьте хотя бы один вопрос.")
        return self


class NewTask(Payload):
    title: Title
    tier: Tier = "core"
    task_type: Kind
    description: Markdown
    config: ConfigInput | None = None


class TaskEdit(Changes):
    title: Title | None = None
    tier: Tier | None = None
    task_type: Kind | None = None
    description: Markdown | None = None
    config: ConfigInput | None = None


class TaskView(ContentView):
    task_type: Kind
    description: str
    config: ConfigInput | None


class SelfCheck(Payload):
    v: Annotated[int, Field(strict=True, ge=1, le=1)]
    completed: StrictBool

    @model_validator(mode="after")
    def checked(self):
        if not self.completed:
            raise ValueError("Подтвердите выполнение.")
        return self


class SelfSubmission(Payload):
    submission_data: SelfCheck


class TextSubmission(Payload):
    text_answer: Body


class Decision(Payload):
    review_status: Literal["accepted", "revision_requested"]
    comment: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=5000, pattern=r"^[^\x00]*$"
        ),
    ]
    score: Exam | None = None

    @model_validator(mode="after")
    def score_matches(self):
        if (self.review_status == "accepted") != (self.score is not None):
            raise ValueError("Оценка нужна только при принятии работы.")
        return self


class ReviewView(Decision):
    model_config = ConfigDict(from_attributes=True)
    reviewer_id: UUID
    created_at: datetime


class Version(Record):
    task_id: UUID
    task_title: str
    student_id: UUID
    student_name: str
    enrollment_id: UUID
    task_type: Kind
    submission_number: int
    text_answer: str | None
    submission_data: SelfCheck | None
    status: Status
    submitted_at: datetime
    completed_at: datetime | None
    reviews: list[ReviewView]
