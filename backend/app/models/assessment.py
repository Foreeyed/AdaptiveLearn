"""Published question bank and assessment configuration required by C11."""

from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.common import Entity, Timestamp, utc_now
from app.models.courses import reference, topic_fk


class Question(Entity, Base):
    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("id", "topic_id"),
        CheckConstraint("btrim(question_text)<>''", name="body"),
        CheckConstraint(
            "question_type IN ('single_choice','multiple_choice')", name="question_type"
        ),
        CheckConstraint("difficulty IN ('easy','medium','hard')", name="difficulty"),
        CheckConstraint("archived_at IS NULL OR NOT is_active", name="archive"),
        CheckConstraint("updated_at>=created_at", name="updated_at"),
        Index(None, "topic_id", "question_type", "is_active"),
    )
    topic_id: Mapped[UUID] = mapped_column(reference("topics"))
    question_text: Mapped[str] = mapped_column(Text)
    question_type: Mapped[str] = mapped_column(String)
    difficulty: Mapped[str | None] = mapped_column(String)
    explanation: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(server_default=true())
    updated_at: Mapped[Timestamp] = mapped_column(default=utc_now, onupdate=utc_now)
    archived_at: Mapped[Timestamp | None]


class QuestionOption(Base):
    __tablename__ = "question_options"
    __table_args__ = (
        CheckConstraint("btrim(option_text)<>''", name="body"),
        CheckConstraint("position>0", name="position"),
        Index(None, "question_id", "position"),
        Index(
            "uq_question_options_live_position",
            "question_id",
            "position",
            unique=True,
            postgresql_where=text("archived_at IS NULL"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    question_id: Mapped[UUID] = mapped_column(reference("questions"))
    option_text: Mapped[str] = mapped_column(Text)
    is_correct: Mapped[bool]
    position: Mapped[int]
    archived_at: Mapped[Timestamp | None]


class TestConfig(Base):
    __tablename__ = "test_configs"
    __table_args__ = (
        UniqueConstraint("course_id", "test_type"),
        UniqueConstraint("id", "course_id", "test_type"),
        CheckConstraint(
            "test_type IN ('diagnostic','intermediate','final')", name="type"
        ),
        CheckConstraint("time_limit_minutes>0", name="timer"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    course_id: Mapped[UUID] = mapped_column(reference("courses"))
    test_type: Mapped[str] = mapped_column(String)
    time_limit_minutes: Mapped[int | None]
    is_active: Mapped[bool] = mapped_column(server_default=false())
    updated_at: Mapped[Timestamp] = mapped_column(default=utc_now, onupdate=utc_now)


class TestTopicConfig(Base):
    __tablename__ = "test_topic_configs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["test_config_id", "course_id", "test_type"],
            ["test_configs.id", "test_configs.course_id", "test_configs.test_type"],
            ondelete="RESTRICT",
            onupdate="RESTRICT",
        ),
        topic_fk(),
        UniqueConstraint("test_config_id", "topic_id"),
        CheckConstraint(
            "single_choice_count>=0 AND multiple_choice_count>=0 AND (single_choice_count>0 OR multiple_choice_count>0)",
            name="counts",
        ),
        Index(None, "topic_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    course_id: Mapped[UUID]
    test_config_id: Mapped[UUID]
    test_type: Mapped[str] = mapped_column(String)
    topic_id: Mapped[UUID]
    single_choice_count: Mapped[int]
    multiple_choice_count: Mapped[int]


class CsvPreview(Entity, Base):
    __tablename__ = "csv_import_previews"
    __table_args__ = (
        Index(None, "course_id", "author_id"),
        Index(None, "expires_at"),
        CheckConstraint(
            "expires_at > created_at AND (consumed_at IS NULL OR (consumed_at >= created_at AND consumed_at < expires_at))",
            name="lifetime",
        ),
    )
    course_id: Mapped[UUID] = mapped_column(reference("courses"))
    author_id: Mapped[UUID] = mapped_column(reference("users"))
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    preview: Mapped[dict] = mapped_column(JSONB)
    expires_at: Mapped[Timestamp]
    consumed_at: Mapped[Timestamp | None]
