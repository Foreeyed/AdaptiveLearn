from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.common import Entity, Timestamp, user_fk, utc_now


def reference(table: str):
    return ForeignKey(f"{table}.id", ondelete="RESTRICT", onupdate="RESTRICT")


class Course(Entity, Base):
    __tablename__ = "courses"
    __table_args__ = (
        CheckConstraint("btrim(title) <> ''", name="title"),
        CheckConstraint(
            "status IN ('draft','active','suspended','archived')", name="status"
        ),
        CheckConstraint(
            "mastery_threshold BETWEEN 50 AND 100 AND exam_threshold BETWEEN 0 AND 100",
            name="thresholds",
        ),
        CheckConstraint("curriculum_version >= 1", name="version"),
        CheckConstraint(
            "(status='archived') = (archived_at IS NOT NULL)", name="archive"
        ),
        CheckConstraint("updated_at >= created_at", name="updated_at"),
        Index(None, "teacher_id", "status"),
    )
    teacher_id: Mapped[UUID] = mapped_column(user_fk())
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String, server_default="draft")
    mastery_threshold: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), server_default="80"
    )
    exam_threshold: Mapped[Decimal] = mapped_column(Numeric(5, 2), server_default="70")
    curriculum_version: Mapped[int] = mapped_column(BigInteger, server_default="1")
    updated_at: Mapped[Timestamp] = mapped_column(default=utc_now, onupdate=utc_now)
    archived_at: Mapped[Timestamp | None]
    is_demo: Mapped[bool] = mapped_column(server_default=false())


class Enrollment(Base):
    __tablename__ = "course_enrollments"
    __table_args__ = (
        UniqueConstraint("course_id", "student_id"),
        UniqueConstraint("id", "course_id"),
        CheckConstraint(
            "(status='active' AND revoked_at IS NULL AND revoked_by IS NULL) OR "
            "(status='revoked' AND revoked_at IS NOT NULL AND revoked_by IS NOT NULL AND revoked_at>=joined_at)",
            name="status",
        ),
        CheckConstraint(
            "rejoin_allowed_at IS NULL OR (status='revoked' AND revoked_by<>student_id AND rejoin_allowed_at>=revoked_at)",
            name="permission",
        ),
        Index(None, "student_id", "status"),
        Index(None, "course_id", "status"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    course_id: Mapped[UUID] = mapped_column(reference("courses"))
    student_id: Mapped[UUID] = mapped_column(user_fk())
    status: Mapped[str] = mapped_column(String, server_default="active")
    joined_at: Mapped[Timestamp] = mapped_column(default=utc_now)
    revoked_by: Mapped[UUID | None] = mapped_column(user_fk())
    revoked_at: Mapped[Timestamp | None]
    rejoin_allowed_at: Mapped[Timestamp | None]


class Invitation(Entity, Base):
    __tablename__ = "course_invitation_codes"
    __table_args__ = (
        CheckConstraint("octet_length(code_hash)=32", name="hash"),
        CheckConstraint(
            "max_uses>0 AND uses_count BETWEEN 0 AND max_uses", name="uses"
        ),
        CheckConstraint("expires_at>created_at", name="expiry"),
        Index(None, "course_id", "is_active"),
    )
    course_id: Mapped[UUID] = mapped_column(reference("courses"))
    code_hash: Mapped[bytes] = mapped_column(unique=True)
    expires_at: Mapped[Timestamp]
    max_uses: Mapped[int]
    uses_count: Mapped[int] = mapped_column(server_default="0")
    is_active: Mapped[bool] = mapped_column(server_default=true())


class Topic(Entity, Base):
    __tablename__ = "topics"
    __table_args__ = (
        UniqueConstraint("id", "course_id"),
        CheckConstraint("position>0", name="position"),
        CheckConstraint("btrim(title)<>''", name="title"),
        CheckConstraint("archived_at IS NULL OR NOT is_active", name="archive"),
        CheckConstraint("updated_at>=created_at", name="updated_at"),
        Index(None, "course_id", "position"),
        Index(
            "uq_topics_live_position",
            "course_id",
            "position",
            unique=True,
            postgresql_where=text("archived_at IS NULL"),
        ),
    )
    course_id: Mapped[UUID] = mapped_column(reference("courses"))
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int]
    is_required: Mapped[bool]
    is_active: Mapped[bool] = mapped_column(server_default=true())
    updated_at: Mapped[Timestamp] = mapped_column(default=utc_now, onupdate=utc_now)
    archived_at: Mapped[Timestamp | None]


def topic_fk(column="topic_id"):
    return ForeignKeyConstraint(
        [column, "course_id"],
        ["topics.id", "topics.course_id"],
        ondelete="RESTRICT",
        onupdate="RESTRICT",
    )


class Prerequisite(Base):
    __tablename__ = "topic_prerequisites"
    __table_args__ = (
        topic_fk(),
        topic_fk("prerequisite_topic_id"),
        CheckConstraint("topic_id<>prerequisite_topic_id", name="distinct_topics"),
        Index(None, "prerequisite_topic_id", "course_id"),
    )
    course_id: Mapped[UUID]
    topic_id: Mapped[UUID] = mapped_column(primary_key=True)
    prerequisite_topic_id: Mapped[UUID] = mapped_column(primary_key=True)
