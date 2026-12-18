"""Stage 3: topics topic_prerequisites."""

import sqlalchemy as sa
from alembic import op

revision = "0003_topics"
down_revision = "0002_courses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "topics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_required", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("btrim(title)<>''", name=op.f("ck_topics_title")),
        sa.CheckConstraint(
            "archived_at IS NULL OR NOT is_active", name=op.f("ck_topics_archive")
        ),
        sa.CheckConstraint("position>0", name=op.f("ck_topics_position")),
        sa.CheckConstraint("updated_at>=created_at", name=op.f("ck_topics_updated_at")),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_topics_course_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_topics")),
        sa.UniqueConstraint("id", "course_id", name=op.f("uq_topics_id_course_id")),
    )
    op.create_index(
        op.f("ix_topics_course_id_position"),
        "topics",
        ["course_id", "position"],
        unique=False,
    )
    op.create_index(
        "uq_topics_live_position",
        "topics",
        ["course_id", "position"],
        unique=True,
        postgresql_where=sa.text("archived_at IS NULL"),
    )
    op.create_table(
        "topic_prerequisites",
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("topic_id", sa.Uuid(), nullable=False),
        sa.Column("prerequisite_topic_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "topic_id<>prerequisite_topic_id",
            name=op.f("ck_topic_prerequisites_distinct_topics"),
        ),
        sa.ForeignKeyConstraint(
            ["prerequisite_topic_id", "course_id"],
            ["topics.id", "topics.course_id"],
            name=op.f("fk_topic_prerequisites_prerequisite_topic_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["topic_id", "course_id"],
            ["topics.id", "topics.course_id"],
            name=op.f("fk_topic_prerequisites_topic_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "topic_id", "prerequisite_topic_id", name=op.f("pk_topic_prerequisites")
        ),
    )
    op.create_index(
        op.f("ix_topic_prerequisites_prerequisite_topic_id_course_id"),
        "topic_prerequisites",
        ["prerequisite_topic_id", "course_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_topic_prerequisites_prerequisite_topic_id_course_id"),
        table_name="topic_prerequisites",
    )
    op.drop_table("topic_prerequisites")
    op.drop_index(
        "uq_topics_live_position",
        table_name="topics",
        postgresql_where=sa.text("archived_at IS NULL"),
    )
    op.drop_index(op.f("ix_topics_course_id_position"), table_name="topics")
    op.drop_table("topics")
