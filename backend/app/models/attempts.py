from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint as Check
from sqlalchemy import (
    Index,
    Numeric,
    text,
)
from sqlalchemy import UniqueConstraint as Unique
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.common import Timestamp
from app.models.content import composite, enrollment_fk
from app.models.courses import reference, topic_fk


class Record:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)


def contexts():
    for label, condition, extra in [
        ("course", "test_type IN ('diagnostic','final')", []),
        ("topic", "test_type='intermediate'", ["topic_id"]),
        ("task", "test_type='auto_test'", ["task_id"]),
    ]:
        keys = ["enrollment_id", "test_type", *extra]
        yield Index(
            "uq_attempt_number_" + label,
            *keys,
            "attempt_number",
            unique=True,
            postgresql_where=text(condition),
        )
        yield Index(
            "uq_attempt_open_" + label,
            *keys,
            unique=True,
            postgresql_where=text(condition + " AND status='in_progress'"),
        )


class Attempt(Record, Base):
    __tablename__ = "test_attempts"
    __table_args__ = (
        enrollment_fk(),
        topic_fk(),
        composite(
            ["test_config_id", "course_id", "test_type"],
            ["test_configs.id", "test_configs.course_id", "test_configs.test_type"],
        ),
        composite(
            ["task_test_config_id", "course_id", "task_id"],
            [
                "task_test_configs.id",
                "task_test_configs.course_id",
                "task_test_configs.task_id",
            ],
        ),
        Unique("id", "enrollment_id", "task_id"),
        Unique("id", "course_id"),
        Unique("id", "enrollment_id"),
        Unique("id", "course_id", "enrollment_id"),
        Index(None, "enrollment_id", "status", "started_at"),
        *contexts(),
        Index(
            "uq_attempt_diagnostic",
            "enrollment_id",
            unique=True,
            postgresql_where=text(
                "test_type='diagnostic' AND status IN ('submitted','expired')"
            ),
        ),
        Index(
            "ix_attempt_due",
            "deadline_at",
            "id",
            postgresql_where=text("status='in_progress' AND deadline_at IS NOT NULL"),
        ),
        Check(
            """test_type IN ('diagnostic','intermediate','final','auto_test')
        AND (test_type='auto_test')=(task_id IS NOT NULL)
        AND (test_type='auto_test')=(task_test_config_id IS NOT NULL)
        AND (test_type='auto_test')=(test_config_id IS NULL)
        AND (test_type='intermediate')=(topic_id IS NOT NULL)""",
            name="context",
        ),
        Check(
            """total_questions>0 AND attempt_number>0 AND (deadline_at IS NULL OR deadline_at>started_at)
        AND (finished_at IS NULL OR finished_at>=started_at)
        AND (submitted_at IS NULL OR (submitted_at BETWEEN started_at AND finished_at AND (deadline_at IS NULL OR submitted_at<=deadline_at)))
        AND (status!='expired' OR (deadline_at IS NOT NULL AND finished_at>deadline_at))""",
            name="time_counts",
        ),
        Check(
            """status IN ('in_progress','submitted','expired','cancelled')
        AND (status='in_progress')=(finished_at IS NULL)
        AND (status='submitted')=(submitted_at IS NOT NULL)
        AND (status='cancelled')=(cancel_reason IS NOT NULL)
        AND (cancel_reason IS NULL OR cancel_reason IN ('student_cancelled','course_suspended','course_archived','access_revoked','account_blocked','student_left'))
        AND (status IN ('submitted','expired'))=(correct_count IS NOT NULL)
        AND (correct_count IS NULL)=(incorrect_count IS NULL)
        AND (correct_count IS NULL)=(score_percent IS NULL)
        AND (correct_count IS NULL OR (correct_count BETWEEN 0 AND total_questions AND incorrect_count=total_questions-correct_count AND score_percent=round(100.0*correct_count/total_questions,2)))""",
            name="state",
        ),
    )
    course_id: Mapped[UUID]
    enrollment_id: Mapped[UUID]
    test_type: Mapped[str]
    test_config_id: Mapped[UUID | None]
    task_test_config_id: Mapped[UUID | None]
    topic_id: Mapped[UUID | None]
    task_id: Mapped[UUID | None]
    attempt_number: Mapped[int]
    status: Mapped[str] = mapped_column(server_default="in_progress")
    started_at: Mapped[Timestamp]
    deadline_at: Mapped[Timestamp | None]
    submitted_at: Mapped[Timestamp | None]
    finished_at: Mapped[Timestamp | None]
    cancel_reason: Mapped[str | None]
    total_questions: Mapped[int]
    correct_count: Mapped[int | None]
    incorrect_count: Mapped[int | None]
    score_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    config_snapshot: Mapped[dict] = mapped_column(JSONB)


class Snapshot(Record, Base):
    __tablename__ = "test_attempt_questions"
    __table_args__ = (
        composite(
            ["attempt_id", "course_id"], ["test_attempts.id", "test_attempts.course_id"]
        ),
        topic_fk(),
        composite(["question_id", "topic_id"], ["questions.id", "questions.topic_id"]),
        Unique("attempt_id", "position"),
        Unique("attempt_id", "question_id"),
        Index(None, "question_id"),
        Check("position>0", name="position"),
    )
    attempt_id: Mapped[UUID]
    course_id: Mapped[UUID]
    topic_id: Mapped[UUID]
    question_id: Mapped[UUID | None]
    position: Mapped[int]
    question_snapshot: Mapped[dict] = mapped_column(JSONB)


class Answer(Record, Base):
    __tablename__ = "test_answers"
    attempt_question_id: Mapped[UUID] = mapped_column(
        reference("test_attempt_questions"), unique=True
    )
    selected_option_ids: Mapped[list] = mapped_column(JSONB)
    is_correct: Mapped[bool | None]
    answered_at: Mapped[Timestamp]


class TopicResult(Record, Base):
    __tablename__ = "test_attempt_topic_results"
    __table_args__ = (
        composite(
            ["attempt_id", "course_id", "enrollment_id"],
            [
                "test_attempts.id",
                "test_attempts.course_id",
                "test_attempts.enrollment_id",
            ],
        ),
        topic_fk(),
        Unique("attempt_id", "topic_id"),
        Unique("id", "enrollment_id", "topic_id"),
        Index(None, "topic_id"),
        Check(
            "total_questions>0 AND correct_count BETWEEN 0 AND total_questions AND score_percent=round(100.0*correct_count/total_questions,2)",
            name="score",
        ),
    )
    attempt_id: Mapped[UUID]
    course_id: Mapped[UUID]
    enrollment_id: Mapped[UUID]
    topic_id: Mapped[UUID]
    total_questions: Mapped[int]
    correct_count: Mapped[int]
    score_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))


class Completion(Record, Base):
    __tablename__ = "course_completions"
    __table_args__ = (
        composite(
            ["final_exam_attempt_id", "enrollment_id"],
            ["test_attempts.id", "test_attempts.enrollment_id"],
        ),
        Unique("enrollment_id"),
        Unique("final_exam_attempt_id"),
        Check("final_score BETWEEN 0 AND 100", name="score"),
    )
    enrollment_id: Mapped[UUID] = mapped_column(reference("course_enrollments"))
    final_exam_attempt_id: Mapped[UUID]
    final_score: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    completed_at: Mapped[Timestamp]
