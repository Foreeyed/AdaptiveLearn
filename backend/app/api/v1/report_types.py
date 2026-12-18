from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

errors = {
    401: {"description": "Сессия недействительна"},
    403: {"description": "Нет права на операцию или не пройдена проверка CSRF"},
    404: {"description": "Ресурс недоступен"},
}


class Metrics(BaseModel):
    progress_percent: float | None
    average_score: float | None


class CourseReport(Metrics):
    students: int
    assessed: int


class Individual(Metrics):
    required: int
    mastered: int


class Overview(Individual):
    course_id: UUID
    title: str


class StudentReport(Individual):
    student_id: UUID
    name: str


class TopicReport(BaseModel):
    topic_id: UUID
    title: str
    assessed: int
    mastered: int
    average_score: float | None


class TopicScore(BaseModel):
    topic_id: UUID
    title: str
    is_required: bool
    score: float | None
    level: Literal["high", "medium", "low"] | None


class Detail(StudentReport):
    topics: list[TopicScore]


class HistoryEntry(BaseModel):
    id: UUID
    test_type: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    correct_count: int | None
    total_questions: int
    score_percent: float | None
    topic: str | None


class NoticeId(BaseModel):
    id: UUID


class Notice(NoticeId):
    title: str
    message: str
    notification_type: str
    created_at: datetime
    is_read: bool


class Unread(BaseModel):
    count: int


class ReadAll(BaseModel):
    updated: int
