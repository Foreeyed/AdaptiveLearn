"""Stage 4: practical_tasks task_test_configs task_submissions task_submission_reviews."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006_practice"
down_revision = "0005_materials"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "practical_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("task_type", sa.String(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("topic_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("tier", sa.String(), server_default="core", nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.true(), nullable=False
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "btrim(description)<>'' AND char_length(description)<=50000",
            name=op.f("ck_practical_tasks_body"),
        ),
        sa.CheckConstraint("btrim(title)<>''", name=op.f("ck_practical_tasks_title")),
        sa.CheckConstraint(
            "task_type IN ('text_answer','self_assessment','auto_test')",
            name=op.f("ck_practical_tasks_type"),
        ),
        sa.CheckConstraint(
            "tier IN ('core','basic','practice','extended')",
            name=op.f("ck_practical_tasks_tier"),
        ),
        sa.CheckConstraint(
            "archived_at IS NULL OR NOT is_active",
            name=op.f("ck_practical_tasks_archive"),
        ),
        sa.CheckConstraint("position>0", name=op.f("ck_practical_tasks_position")),
        sa.CheckConstraint(
            "updated_at>=created_at", name=op.f("ck_practical_tasks_updated_at")
        ),
        sa.ForeignKeyConstraint(
            ["topic_id", "course_id"],
            ["topics.id", "topics.course_id"],
            name=op.f("fk_practical_tasks_topic_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_practical_tasks")),
        sa.UniqueConstraint(
            "id",
            "course_id",
            "task_type",
            name=op.f("uq_practical_tasks_id_course_id_task_type"),
        ),
        sa.UniqueConstraint(
            "id", "topic_id", name=op.f("uq_practical_tasks_id_topic_id")
        ),
    )
    op.create_index(
        op.f("ix_practical_tasks_topic_id_tier_position"),
        "practical_tasks",
        ["topic_id", "tier", "position"],
        unique=False,
    )
    op.create_table(
        "task_test_configs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("task_type", sa.String(), server_default="auto_test", nullable=False),
        sa.Column("single_choice_count", sa.Integer(), nullable=False),
        sa.Column("multiple_choice_count", sa.Integer(), nullable=False),
        sa.Column("time_limit_minutes", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "task_type='auto_test'", name=op.f("ck_task_test_configs_type")
        ),
        sa.CheckConstraint(
            "single_choice_count>=0 AND multiple_choice_count>=0 AND (single_choice_count>0 OR multiple_choice_count>0)",
            name=op.f("ck_task_test_configs_counts"),
        ),
        sa.CheckConstraint(
            "time_limit_minutes>0", name=op.f("ck_task_test_configs_timer")
        ),
        sa.ForeignKeyConstraint(
            ["task_id", "course_id", "task_type"],
            [
                "practical_tasks.id",
                "practical_tasks.course_id",
                "practical_tasks.task_type",
            ],
            name=op.f("fk_task_test_configs_task_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_test_configs")),
        sa.UniqueConstraint(
            "id",
            "course_id",
            "task_id",
            name=op.f("uq_task_test_configs_id_course_id_task_id"),
        ),
        sa.UniqueConstraint("task_id", name=op.f("uq_task_test_configs_task_id")),
    )
    op.create_table(
        "task_submissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("enrollment_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("task_type", sa.String(), nullable=False),
        sa.Column("submission_number", sa.Integer(), nullable=False),
        sa.Column("text_answer", sa.Text(), nullable=True),
        sa.Column(
            "submission_data",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("test_attempt_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(status='completed')=(completed_at IS NOT NULL) AND updated_at>=submitted_at AND (completed_at IS NULL OR completed_at>=submitted_at)",
            name=op.f("ck_task_submissions_timestamps"),
        ),
        sa.CheckConstraint(
            "(task_type='self_assessment' AND text_answer IS NULL AND submission_data IS NOT NULL\n            AND submission_data='{\"v\": 1,\"completed\": true}'::jsonb AND status='completed') OR\n            (task_type='text_answer' AND text_answer IS NOT NULL AND btrim(text_answer)<>'' AND submission_data IS NULL\n            AND status IN ('submitted','completed','revision_requested'))",
            name=op.f("ck_task_submissions_shape"),
        ),
        sa.CheckConstraint(
            "submission_number>=1", name=op.f("ck_task_submissions_number")
        ),
        sa.CheckConstraint(
            "test_attempt_id IS NULL", name=op.f("ck_task_submissions_before_attempts")
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id", "course_id"],
            ["course_enrollments.id", "course_enrollments.course_id"],
            name=op.f("fk_task_submissions_enrollment_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["task_id", "course_id", "task_type"],
            [
                "practical_tasks.id",
                "practical_tasks.course_id",
                "practical_tasks.task_type",
            ],
            name=op.f("fk_task_submissions_task_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_submissions")),
        sa.UniqueConstraint(
            "task_id",
            "enrollment_id",
            "submission_number",
            name=op.f("uq_task_submissions_task_id_enrollment_id_submission_number"),
        ),
        sa.UniqueConstraint(
            "test_attempt_id", name=op.f("uq_task_submissions_test_attempt_id")
        ),
    )
    op.create_index(
        op.f("ix_task_submissions_enrollment_id_status"),
        "task_submissions",
        ["enrollment_id", "status"],
        unique=False,
    )
    op.create_table(
        "task_submission_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=False),
        sa.Column("score", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("review_status", sa.String(), nullable=False),
        sa.CheckConstraint(
            "(review_status='accepted' AND score IS NOT NULL AND score BETWEEN 0 AND 100) OR (review_status='revision_requested' AND score IS NULL)",
            name=op.f("ck_task_submission_reviews_decision"),
        ),
        sa.CheckConstraint(
            "btrim(comment)<>''", name=op.f("ck_task_submission_reviews_comment")
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"],
            ["users.id"],
            name=op.f("fk_task_submission_reviews_reviewer_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["task_submissions.id"],
            name=op.f("fk_task_submission_reviews_submission_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_submission_reviews")),
    )
    op.create_index(
        op.f("ix_task_submission_reviews_reviewer_id"),
        "task_submission_reviews",
        ["reviewer_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_task_submission_reviews_submission_id_created_at"),
        "task_submission_reviews",
        ["submission_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_task_submission_reviews_submission_id_created_at"),
        table_name="task_submission_reviews",
    )
    op.drop_index(
        op.f("ix_task_submission_reviews_reviewer_id"),
        table_name="task_submission_reviews",
    )
    op.drop_table("task_submission_reviews")
    op.drop_index(
        op.f("ix_task_submissions_enrollment_id_status"), table_name="task_submissions"
    )
    op.drop_table("task_submissions")
    op.drop_table("task_test_configs")
    op.drop_index(
        op.f("ix_practical_tasks_topic_id_tier_position"), table_name="practical_tasks"
    )
    op.drop_table("practical_tasks")
