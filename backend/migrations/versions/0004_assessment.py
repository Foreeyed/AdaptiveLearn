"""Stage 3: questions question_options test_configs test_topic_configs."""

import sqlalchemy as sa
from alembic import op

revision = "0004_assessment"
down_revision = "0003_topics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "questions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("topic_id", sa.Uuid(), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("question_type", sa.String(), nullable=False),
        sa.Column("difficulty", sa.String(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("btrim(question_text)<>''", name=op.f("ck_questions_body")),
        sa.CheckConstraint(
            "difficulty IN ('easy','medium','hard')",
            name=op.f("ck_questions_difficulty"),
        ),
        sa.CheckConstraint(
            "question_type IN ('single_choice','multiple_choice')",
            name=op.f("ck_questions_question_type"),
        ),
        sa.CheckConstraint(
            "archived_at IS NULL OR NOT is_active", name=op.f("ck_questions_archive")
        ),
        sa.CheckConstraint(
            "updated_at>=created_at", name=op.f("ck_questions_updated_at")
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            name=op.f("fk_questions_topic_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_questions")),
        sa.UniqueConstraint("id", "topic_id", name=op.f("uq_questions_id_topic_id")),
    )
    op.create_index(
        op.f("ix_questions_topic_id_question_type_is_active"),
        "questions",
        ["topic_id", "question_type", "is_active"],
        unique=False,
    )
    op.create_table(
        "question_options",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("option_text", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "btrim(option_text)<>''", name=op.f("ck_question_options_body")
        ),
        sa.CheckConstraint("position>0", name=op.f("ck_question_options_position")),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["questions.id"],
            name=op.f("fk_question_options_question_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_question_options")),
    )
    op.create_index(
        op.f("ix_question_options_question_id_position"),
        "question_options",
        ["question_id", "position"],
        unique=False,
    )
    op.create_index(
        "uq_question_options_live_position",
        "question_options",
        ["question_id", "position"],
        unique=True,
        postgresql_where=sa.text("archived_at IS NULL"),
    )
    op.create_table(
        "test_configs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("test_type", sa.String(), nullable=False),
        sa.Column("time_limit_minutes", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "test_type IN ('diagnostic','intermediate','final')",
            name=op.f("ck_test_configs_type"),
        ),
        sa.CheckConstraint("time_limit_minutes>0", name=op.f("ck_test_configs_timer")),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_test_configs_course_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_test_configs")),
        sa.UniqueConstraint(
            "course_id", "test_type", name=op.f("uq_test_configs_course_id_test_type")
        ),
        sa.UniqueConstraint(
            "id",
            "course_id",
            "test_type",
            name=op.f("uq_test_configs_id_course_id_test_type"),
        ),
    )
    op.create_table(
        "test_topic_configs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("test_config_id", sa.Uuid(), nullable=False),
        sa.Column("test_type", sa.String(), nullable=False),
        sa.Column("topic_id", sa.Uuid(), nullable=False),
        sa.Column("single_choice_count", sa.Integer(), nullable=False),
        sa.Column("multiple_choice_count", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "single_choice_count>=0 AND multiple_choice_count>=0 AND (single_choice_count>0 OR multiple_choice_count>0)",
            name=op.f("ck_test_topic_configs_counts"),
        ),
        sa.ForeignKeyConstraint(
            ["test_config_id", "course_id", "test_type"],
            ["test_configs.id", "test_configs.course_id", "test_configs.test_type"],
            name=op.f("fk_test_topic_configs_test_config_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["topic_id", "course_id"],
            ["topics.id", "topics.course_id"],
            name=op.f("fk_test_topic_configs_topic_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_test_topic_configs")),
        sa.UniqueConstraint(
            "test_config_id",
            "topic_id",
            name=op.f("uq_test_topic_configs_test_config_id_topic_id"),
        ),
    )
    op.create_index(
        op.f("ix_test_topic_configs_topic_id"),
        "test_topic_configs",
        ["topic_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_test_topic_configs_topic_id"), table_name="test_topic_configs"
    )
    op.drop_table("test_topic_configs")
    op.drop_table("test_configs")
    op.drop_index(
        "uq_question_options_live_position",
        table_name="question_options",
        postgresql_where=sa.text("archived_at IS NULL"),
    )
    op.drop_index(
        op.f("ix_question_options_question_id_position"), table_name="question_options"
    )
    op.drop_table("question_options")
    op.drop_index(
        op.f("ix_questions_topic_id_question_type_is_active"), table_name="questions"
    )
    op.drop_table("questions")
