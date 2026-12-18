from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StrictBool, model_validator

from app.api.v1.auth_common import Payload
from app.api.v1.content_types import Markdown
from app.api.v1.course_types import Record

QuestionType = Literal["single_choice", "multiple_choice"]
Difficulty = Literal["easy", "medium", "hard"]


class OptionInput(Payload):
    option_text: Markdown
    is_correct: StrictBool


Options = Annotated[list[OptionInput], Field(min_length=2, max_length=50)]


class NewQuestion(Payload):
    question_text: Markdown
    question_type: QuestionType
    difficulty: Difficulty | None = None
    explanation: Markdown | None = None
    options: Options


class QuestionEdit(Payload):
    question_text: Markdown | None = None
    question_type: QuestionType | None = None
    difficulty: Difficulty | None = None
    explanation: Markdown | None = None
    options: Options | None = None


    @model_validator(mode="after")
    def check_fields(self):
        required = {"question_text", "question_type", "options"}
        if not self.model_fields_set or any(
            getattr(self, key) is None for key in required & self.model_fields_set
        ):
            raise ValueError("Укажите изменяемые поля.")
        return self


class OptionView(Record):
    option_text: str
    is_correct: bool
    position: int


class QuestionView(Record):
    topic_id: UUID
    question_text: str
    question_type: QuestionType
    difficulty: Difficulty | None
    explanation: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    options: list[OptionView]
