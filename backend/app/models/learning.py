from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, Index, Numeric, Text, false, text
from sqlalchemy import CheckConstraint as Check
from sqlalchemy import UniqueConstraint as Unique
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.common import Entity, Timestamp, user_fk, utc_now
from app.models.content import composite, enrollment_fk
from app.models.courses import reference, topic_fk


class Plan(Entity, Base):
    __tablename__ = "learning_plans"
    __table_args__ = (
        enrollment_fk(),
        Unique("id", "enrollment_id", "course_id"),
        Index(None, "enrollment_id", "status"),
        Index(
            "uq_learning_plan_active",
            "enrollment_id",
            unique=True,
            postgresql_where=text("status='active'"),
        ),
        Check("status IN ('active','archived') AND synced_version>=1", name="state"),
    )
    enrollment_id: Mapped[UUID]
    course_id: Mapped[UUID]
    status: Mapped[str] = mapped_column(server_default="active")
    synced_version: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[Timestamp] = mapped_column(default=utc_now, onupdate=utc_now)


class PlanItem(Base):
    __tablename__ = "learning_plan_items"
    __table_args__ = (
        composite(
            ["learning_plan_id", "enrollment_id", "course_id"],
            [
                "learning_plans.id",
                "learning_plans.enrollment_id",
                "learning_plans.course_id",
            ],
        ),
        topic_fk(),
        composite(
            ["latest_result_id", "enrollment_id", "topic_id"],
            [
                "test_attempt_topic_results.id",
                "test_attempt_topic_results.enrollment_id",
                "test_attempt_topic_results.topic_id",
            ],
        ),
        Unique("learning_plan_id", "topic_id"),
        Unique("id", "topic_id"),
        Unique("id", "learning_plan_id"),
        Index(None, "topic_id"),
        Index(None, "learning_plan_id", "position"),
        Check(
            """mastery_status IN ('not_assessed','in_progress','mastered','requires_review')
        AND priority IN ('low','medium','high') AND position>=1 AND failure_streak>=0
        AND (mastery_status IN ('mastered','requires_review'))=(mastered_at IS NOT NULL)
        AND (mastery_status='requires_review')=(review_required_at IS NOT NULL)""",
            name="state",
        ),
        Check(
            """num_nonnulls(latest_result_id,latest_score,knowledge_level,last_assessed_at) IN (0,4)
        AND knowledge_level IN ('low','medium','high') AND latest_score BETWEEN 0 AND 100""",
            name="result",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    learning_plan_id: Mapped[UUID]
    enrollment_id: Mapped[UUID]
    course_id: Mapped[UUID]
    topic_id: Mapped[UUID]
    latest_result_id: Mapped[UUID | None]
    mastery_status: Mapped[str] = mapped_column(server_default="not_assessed")
    knowledge_level: Mapped[str | None]
    latest_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    priority: Mapped[str]
    position: Mapped[int]
    failure_streak: Mapped[int] = mapped_column(server_default="0")
    mastered_at: Mapped[Timestamp | None]
    review_required_at: Mapped[Timestamp | None]
    last_assessed_at: Mapped[Timestamp | None]
    archived_at: Mapped[Timestamp | None]
    updated_at: Mapped[Timestamp] = mapped_column(default=utc_now, onupdate=utc_now)


class Assignment(Base):
    __tablename__ = "plan_assignments"
    __table_args__ = (
        composite(
            ["plan_item_id", "topic_id"],
            ["learning_plan_items.id", "learning_plan_items.topic_id"],
        ),
        composite(
            ["content_block_id", "topic_id"],
            ["content_blocks.id", "content_blocks.topic_id"],
        ),
        composite(
            ["practical_task_id", "topic_id"],
            ["practical_tasks.id", "practical_tasks.topic_id"],
        ),
        Index(None, "plan_item_id", "status"),
        Index(None, "assigned_by"),
        *(
            Index(
                "uq_plan_active_" + field,
                "plan_item_id",
                field,
                "source",
                unique=True,
                postgresql_where=text(f"status='active' AND {field} IS NOT NULL"),
            )
            for field in ("content_block_id", "practical_task_id")
        ),
        Check(
            """assignment_type IN ('material','task')
        AND (assignment_type='material')=(content_block_id IS NOT NULL)
        AND (assignment_type='task')=(practical_task_id IS NOT NULL)
        AND source IN ('algorithm','teacher') AND (source='teacher')=(assigned_by IS NOT NULL)""",
            name="target",
        ),
        Check(
            """status IN ('active','completed','cancelled')
        AND (status='completed')=(completed_at IS NOT NULL)
        AND (status='cancelled')=(cancelled_at IS NOT NULL)""",
            name="state",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    plan_item_id: Mapped[UUID]
    topic_id: Mapped[UUID]
    content_block_id: Mapped[UUID | None]
    practical_task_id: Mapped[UUID | None]
    assignment_type: Mapped[str]
    source: Mapped[str]
    assigned_by: Mapped[UUID | None] = mapped_column(user_fk())
    status: Mapped[str] = mapped_column(server_default="active")
    assigned_at: Mapped[Timestamp] = mapped_column(default=utc_now)
    completed_at: Mapped[Timestamp | None]
    cancelled_at: Mapped[Timestamp | None]
    reason: Mapped[str | None] = mapped_column(Text)


class PlanLog(Entity, Base):
    __tablename__ = "plan_change_logs"
    __table_args__ = (
        composite(
            ["plan_item_id", "learning_plan_id"],
            ["learning_plan_items.id", "learning_plan_items.learning_plan_id"],
        ),
        Index(None, "learning_plan_id", "created_at"),
        Index(None, "plan_item_id", "created_at"),
        Check(
            "change_type IN ('sync','assessment','priority','reorder','assignment','review_request','archive') AND btrim(reason)<>'' AND num_nonnulls(old_value,new_value)>0",
            name="event",
        ),
    )
    learning_plan_id: Mapped[UUID] = mapped_column(reference("learning_plans"))
    plan_item_id: Mapped[UUID | None]
    changed_by: Mapped[UUID | None] = mapped_column(user_fk())
    change_type: Mapped[str]
    old_value: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    new_value: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    reason: Mapped[str] = mapped_column(Text)


class Notification(Entity, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index(None, "user_id", "is_read", "created_at"),
        Check(
            "notification_type IN ('assignment','review_request','submission_review','repeated_failure','content_missing','course_completed','access_changed')",
            name="kind",
        ),
    )
    user_id: Mapped[UUID] = mapped_column(user_fk())
    notification_type: Mapped[str]
    title: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(server_default=false())
    deleted_at: Mapped[Timestamp | None]
