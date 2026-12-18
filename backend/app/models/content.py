from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint as Check
from sqlalchemy import ForeignKeyConstraint, Index, Numeric, String, Text, false, true
from sqlalchemy import UniqueConstraint as Unique
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.common import Entity, Timestamp, user_fk, utc_now
from app.models.courses import reference, topic_fk


def composite(local, remote):
    return ForeignKeyConstraint(local, remote, ondelete="RESTRICT", onupdate="RESTRICT")


def enrollment_fk():
    return composite(
        ["enrollment_id", "course_id"],
        ["course_enrollments.id", "course_enrollments.course_id"],
    )


def task_fk():
    return composite(
        ["task_id", "course_id", "task_type"],
        [
            "practical_tasks.id",
            "practical_tasks.course_id",
            "practical_tasks.task_type",
        ],
    )


def content_rules():
    return (
        topic_fk(),
        Unique("id", "topic_id"),
        Index(None, "topic_id", "tier", "position"),
        Check("position>0", name="position"),
        Check("btrim(title)<>''", name="title"),
        Check("tier IN ('core','basic','practice','extended')", name="tier"),
        Check("archived_at IS NULL OR NOT is_active", name="archive"),
        Check("updated_at>=created_at", name="updated_at"),
    )


class Content(Entity):
    course_id: Mapped[UUID]
    topic_id: Mapped[UUID]
    title: Mapped[str] = mapped_column(Text)
    tier: Mapped[str] = mapped_column(String, server_default="core")
    position: Mapped[int]
    is_active: Mapped[bool] = mapped_column(server_default=true())
    updated_at: Mapped[Timestamp] = mapped_column(default=utc_now, onupdate=utc_now)
    archived_at: Mapped[Timestamp | None]


class Material(Content, Base):
    __tablename__ = "content_blocks"
    __table_args__ = (
        *content_rules(),
        Unique("id", "course_id"),
        Check("btrim(content)<>'' AND char_length(content)<=50000", name="body"),
    )
    content: Mapped[str] = mapped_column(Text)


class Link(Base):
    __tablename__ = "content_block_links"
    __table_args__ = (
        Index(None, "content_block_id", "position"),
        Check("position>0", name="position"),
        Check("btrim(title)<>''", name="title"),
        Check("url ~* '^https?://[^/[:space:]]+'", name="url"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    content_block_id: Mapped[UUID] = mapped_column(reference("content_blocks"))
    url: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    position: Mapped[int]
    archived_at: Mapped[Timestamp | None]


class Reading(Base):
    __tablename__ = "content_block_progress"
    __table_args__ = (
        enrollment_fk(),
        composite(
            ["content_block_id", "course_id"],
            ["content_blocks.id", "content_blocks.course_id"],
        ),
        Unique("enrollment_id", "content_block_id"),
        Index(None, "content_block_id"),
        Check("is_completed=(completed_at IS NOT NULL)", name="completed"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    course_id: Mapped[UUID]
    enrollment_id: Mapped[UUID]
    content_block_id: Mapped[UUID]
    is_completed: Mapped[bool] = mapped_column(server_default=false())
    completed_at: Mapped[Timestamp | None]


class Task(Content, Base):
    __tablename__ = "practical_tasks"
    __table_args__ = (
        *content_rules(),
        Unique("id", "course_id", "task_type"),
        Check(
            "task_type IN ('text_answer','self_assessment','auto_test')", name="type"
        ),
        Check(
            "btrim(description)<>'' AND char_length(description)<=50000", name="body"
        ),
    )
    description: Mapped[str] = mapped_column(Text)
    task_type: Mapped[str] = mapped_column(String)


class TaskConfig(Base):
    __tablename__ = "task_test_configs"
    __table_args__ = (
        task_fk(),
        Unique("id", "course_id", "task_id"),
        Check("task_type='auto_test'", name="type"),
        Check(
            "single_choice_count>=0 AND multiple_choice_count>=0 AND (single_choice_count>0 OR multiple_choice_count>0)",
            name="counts",
        ),
        Check("time_limit_minutes>0", name="timer"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    task_id: Mapped[UUID] = mapped_column(unique=True)
    course_id: Mapped[UUID]
    task_type: Mapped[str] = mapped_column(String, server_default="auto_test")
    single_choice_count: Mapped[int]
    multiple_choice_count: Mapped[int]
    time_limit_minutes: Mapped[int | None]
    updated_at: Mapped[Timestamp] = mapped_column(default=utc_now, onupdate=utc_now)


class Submission(Base):
    __tablename__ = "task_submissions"
    __table_args__ = (
        task_fk(),
        enrollment_fk(),
        Unique("task_id", "enrollment_id", "submission_number"),
        Index(None, "enrollment_id", "status"),
        Check("submission_number>=1", name="number"),
        composite(
            ["test_attempt_id", "enrollment_id", "task_id"],
            [
                "test_attempts.id",
                "test_attempts.enrollment_id",
                "test_attempts.task_id",
            ],
        ),
        Check("(test_attempt_id IS NOT NULL)=(task_type='auto_test')", name="attempt"),
        Check(
            """(task_type='self_assessment' AND text_answer IS NULL AND submission_data IS NOT NULL
            AND submission_data='{"v": 1,"completed": true}'::jsonb AND status='completed') OR
            (task_type='text_answer' AND text_answer IS NOT NULL AND btrim(text_answer)<>'' AND submission_data IS NULL
            AND status IN ('submitted','completed','revision_requested')) OR (task_type='auto_test' AND text_answer IS NULL AND submission_data IS NULL AND status='completed')""",
            name="shape",
        ),
        Check(
            "(status='completed')=(completed_at IS NOT NULL) AND updated_at>=submitted_at AND (completed_at IS NULL OR completed_at>=submitted_at)",
            name="timestamps",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    task_id: Mapped[UUID]
    enrollment_id: Mapped[UUID]
    course_id: Mapped[UUID]
    task_type: Mapped[str] = mapped_column(String)
    submission_number: Mapped[int]
    text_answer: Mapped[str | None] = mapped_column(Text)
    submission_data: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    test_attempt_id: Mapped[UUID | None] = mapped_column(unique=True)
    status: Mapped[str] = mapped_column(String)
    submitted_at: Mapped[Timestamp] = mapped_column(default=utc_now)
    completed_at: Mapped[Timestamp | None]
    updated_at: Mapped[Timestamp] = mapped_column(default=utc_now, onupdate=utc_now)


class Review(Entity, Base):
    __tablename__ = "task_submission_reviews"
    __table_args__ = (
        Index(None, "submission_id", "created_at"),
        Index(None, "reviewer_id"),
        Check("btrim(comment)<>''", name="comment"),
        Check(
            "(review_status='accepted' AND score IS NOT NULL AND score BETWEEN 0 AND 100) OR (review_status='revision_requested' AND score IS NULL)",
            name="decision",
        ),
    )
    submission_id: Mapped[UUID] = mapped_column(reference("task_submissions"))
    reviewer_id: Mapped[UUID] = mapped_column(user_fk())
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    comment: Mapped[str] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(String)
