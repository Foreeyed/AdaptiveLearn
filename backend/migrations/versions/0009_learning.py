"""Learning plans, assignments and adaptation events."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009_learning"
down_revision = "0008_csv_preview"


def upgrade():
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("notification_type", sa.String(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "notification_type IN ('assignment','review_request','submission_review','repeated_failure','content_missing','course_completed','access_changed')",
            name=op.f("ck_notifications_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_notifications_user_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(
        op.f("ix_notifications_user_id_is_read_created_at"),
        "notifications",
        ["user_id", "is_read", "created_at"],
        unique=False,
    )
    op.create_table(
        "learning_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("enrollment_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(), server_default="active", nullable=False),
        sa.Column("synced_version", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('active','archived') AND synced_version>=1",
            name=op.f("ck_learning_plans_state"),
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id", "course_id"],
            ["course_enrollments.id", "course_enrollments.course_id"],
            name=op.f("fk_learning_plans_enrollment_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_learning_plans")),
        sa.UniqueConstraint(
            "id",
            "enrollment_id",
            "course_id",
            name=op.f("uq_learning_plans_id_enrollment_id_course_id"),
        ),
    )
    op.create_index(
        op.f("ix_learning_plans_enrollment_id_status"),
        "learning_plans",
        ["enrollment_id", "status"],
        unique=False,
    )
    op.create_index(
        "uq_learning_plan_active",
        "learning_plans",
        ["enrollment_id"],
        unique=True,
        postgresql_where=sa.text("status='active'"),
    )
    op.create_table(
        "learning_plan_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("learning_plan_id", sa.Uuid(), nullable=False),
        sa.Column("enrollment_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("topic_id", sa.Uuid(), nullable=False),
        sa.Column("latest_result_id", sa.Uuid(), nullable=True),
        sa.Column(
            "mastery_status", sa.String(), server_default="not_assessed", nullable=False
        ),
        sa.Column("knowledge_level", sa.String(), nullable=True),
        sa.Column("latest_score", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("priority", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("failure_streak", sa.Integer(), server_default="0", nullable=False),
        sa.Column("mastered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_required_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_assessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "mastery_status IN ('not_assessed','in_progress','mastered','requires_review')\n        AND priority IN ('low','medium','high') AND position>=1 AND failure_streak>=0\n        AND (mastery_status IN ('mastered','requires_review'))=(mastered_at IS NOT NULL)\n        AND (mastery_status='requires_review')=(review_required_at IS NOT NULL)",
            name=op.f("ck_learning_plan_items_state"),
        ),
        sa.CheckConstraint(
            "num_nonnulls(latest_result_id,latest_score,knowledge_level,last_assessed_at) IN (0,4)\n        AND knowledge_level IN ('low','medium','high') AND latest_score BETWEEN 0 AND 100",
            name=op.f("ck_learning_plan_items_result"),
        ),
        sa.ForeignKeyConstraint(
            ["latest_result_id", "enrollment_id", "topic_id"],
            [
                "test_attempt_topic_results.id",
                "test_attempt_topic_results.enrollment_id",
                "test_attempt_topic_results.topic_id",
            ],
            name=op.f("fk_learning_plan_items_latest_result_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["learning_plan_id", "enrollment_id", "course_id"],
            [
                "learning_plans.id",
                "learning_plans.enrollment_id",
                "learning_plans.course_id",
            ],
            name=op.f("fk_learning_plan_items_learning_plan_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["topic_id", "course_id"],
            ["topics.id", "topics.course_id"],
            name=op.f("fk_learning_plan_items_topic_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_learning_plan_items")),
        sa.UniqueConstraint(
            "id",
            "learning_plan_id",
            name=op.f("uq_learning_plan_items_id_learning_plan_id"),
        ),
        sa.UniqueConstraint(
            "id", "topic_id", name=op.f("uq_learning_plan_items_id_topic_id")
        ),
        sa.UniqueConstraint(
            "learning_plan_id",
            "topic_id",
            name=op.f("uq_learning_plan_items_learning_plan_id_topic_id"),
        ),
    )
    op.create_index(
        op.f("ix_learning_plan_items_learning_plan_id_position"),
        "learning_plan_items",
        ["learning_plan_id", "position"],
        unique=False,
    )
    op.create_index(
        op.f("ix_learning_plan_items_topic_id"),
        "learning_plan_items",
        ["topic_id"],
        unique=False,
    )
    op.create_table(
        "plan_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_item_id", sa.Uuid(), nullable=False),
        sa.Column("topic_id", sa.Uuid(), nullable=False),
        sa.Column("content_block_id", sa.Uuid(), nullable=True),
        sa.Column("practical_task_id", sa.Uuid(), nullable=True),
        sa.Column("assignment_type", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("assigned_by", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(), server_default="active", nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "assignment_type IN ('material','task')\n        AND (assignment_type='material')=(content_block_id IS NOT NULL)\n        AND (assignment_type='task')=(practical_task_id IS NOT NULL)\n        AND source IN ('algorithm','teacher') AND (source='teacher')=(assigned_by IS NOT NULL)",
            name=op.f("ck_plan_assignments_target"),
        ),
        sa.CheckConstraint(
            "status IN ('active','completed','cancelled')\n        AND (status='completed')=(completed_at IS NOT NULL)\n        AND (status='cancelled')=(cancelled_at IS NOT NULL)",
            name=op.f("ck_plan_assignments_state"),
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by"],
            ["users.id"],
            name=op.f("fk_plan_assignments_assigned_by"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["content_block_id", "topic_id"],
            ["content_blocks.id", "content_blocks.topic_id"],
            name=op.f("fk_plan_assignments_content_block_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["plan_item_id", "topic_id"],
            ["learning_plan_items.id", "learning_plan_items.topic_id"],
            name=op.f("fk_plan_assignments_plan_item_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["practical_task_id", "topic_id"],
            ["practical_tasks.id", "practical_tasks.topic_id"],
            name=op.f("fk_plan_assignments_practical_task_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan_assignments")),
    )
    op.create_index(
        op.f("ix_plan_assignments_assigned_by"),
        "plan_assignments",
        ["assigned_by"],
        unique=False,
    )
    op.create_index(
        op.f("ix_plan_assignments_plan_item_id_status"),
        "plan_assignments",
        ["plan_item_id", "status"],
        unique=False,
    )
    op.create_index(
        "uq_plan_active_content_block_id",
        "plan_assignments",
        ["plan_item_id", "content_block_id", "source"],
        unique=True,
        postgresql_where=sa.text("status='active' AND content_block_id IS NOT NULL"),
    )
    op.create_index(
        "uq_plan_active_practical_task_id",
        "plan_assignments",
        ["plan_item_id", "practical_task_id", "source"],
        unique=True,
        postgresql_where=sa.text("status='active' AND practical_task_id IS NOT NULL"),
    )
    op.create_table(
        "plan_change_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("learning_plan_id", sa.Uuid(), nullable=False),
        sa.Column("plan_item_id", sa.Uuid(), nullable=True),
        sa.Column("changed_by", sa.Uuid(), nullable=True),
        sa.Column("change_type", sa.String(), nullable=False),
        sa.Column(
            "old_value",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "new_value",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "change_type IN ('sync','assessment','priority','reorder','assignment','review_request','archive') AND btrim(reason)<>'' AND num_nonnulls(old_value,new_value)>0",
            name=op.f("ck_plan_change_logs_event"),
        ),
        sa.ForeignKeyConstraint(
            ["changed_by"],
            ["users.id"],
            name=op.f("fk_plan_change_logs_changed_by"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["learning_plan_id"],
            ["learning_plans.id"],
            name=op.f("fk_plan_change_logs_learning_plan_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["plan_item_id", "learning_plan_id"],
            ["learning_plan_items.id", "learning_plan_items.learning_plan_id"],
            name=op.f("fk_plan_change_logs_plan_item_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan_change_logs")),
    )
    op.create_index(
        op.f("ix_plan_change_logs_learning_plan_id_created_at"),
        "plan_change_logs",
        ["learning_plan_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_plan_change_logs_plan_item_id_created_at"),
        "plan_change_logs",
        ["plan_item_id", "created_at"],
        unique=False,
    )
    op.execute("""CREATE FUNCTION protect_plan_log() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'Immutable plan history'; END $$""")
    op.execute(
        "CREATE TRIGGER protect_log BEFORE UPDATE OR DELETE ON plan_change_logs FOR EACH ROW EXECUTE FUNCTION protect_plan_log()"
    )


def downgrade():
    for table in [
        "notifications",
        "plan_change_logs",
        "plan_assignments",
        "learning_plan_items",
        "learning_plans",
    ]:
        op.drop_table(table)
    op.execute("DROP FUNCTION protect_plan_log()")
