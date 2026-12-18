"""Stage 4: content_blocks content_block_links content_block_progress."""

import sqlalchemy as sa
from alembic import op

revision = "0005_materials"
down_revision = "0004_assessment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "content_blocks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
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
            "btrim(content)<>'' AND char_length(content)<=50000",
            name=op.f("ck_content_blocks_body"),
        ),
        sa.CheckConstraint("btrim(title)<>''", name=op.f("ck_content_blocks_title")),
        sa.CheckConstraint(
            "tier IN ('core','basic','practice','extended')",
            name=op.f("ck_content_blocks_tier"),
        ),
        sa.CheckConstraint(
            "archived_at IS NULL OR NOT is_active",
            name=op.f("ck_content_blocks_archive"),
        ),
        sa.CheckConstraint("position>0", name=op.f("ck_content_blocks_position")),
        sa.CheckConstraint(
            "updated_at>=created_at", name=op.f("ck_content_blocks_updated_at")
        ),
        sa.ForeignKeyConstraint(
            ["topic_id", "course_id"],
            ["topics.id", "topics.course_id"],
            name=op.f("fk_content_blocks_topic_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_blocks")),
        sa.UniqueConstraint(
            "id", "course_id", name=op.f("uq_content_blocks_id_course_id")
        ),
        sa.UniqueConstraint(
            "id", "topic_id", name=op.f("uq_content_blocks_id_topic_id")
        ),
    )
    op.create_index(
        op.f("ix_content_blocks_topic_id_tier_position"),
        "content_blocks",
        ["topic_id", "tier", "position"],
        unique=False,
    )
    op.create_table(
        "content_block_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content_block_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "btrim(title)<>''", name=op.f("ck_content_block_links_title")
        ),
        sa.CheckConstraint(
            "url ~* '^https?://[^/[:space:]]+'", name=op.f("ck_content_block_links_url")
        ),
        sa.CheckConstraint("position>0", name=op.f("ck_content_block_links_position")),
        sa.ForeignKeyConstraint(
            ["content_block_id"],
            ["content_blocks.id"],
            name=op.f("fk_content_block_links_content_block_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_block_links")),
    )
    op.create_index(
        op.f("ix_content_block_links_content_block_id_position"),
        "content_block_links",
        ["content_block_id", "position"],
        unique=False,
    )
    op.create_table(
        "content_block_progress",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("enrollment_id", sa.Uuid(), nullable=False),
        sa.Column("content_block_id", sa.Uuid(), nullable=False),
        sa.Column(
            "is_completed", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "is_completed=(completed_at IS NOT NULL)",
            name=op.f("ck_content_block_progress_completed"),
        ),
        sa.ForeignKeyConstraint(
            ["content_block_id", "course_id"],
            ["content_blocks.id", "content_blocks.course_id"],
            name=op.f("fk_content_block_progress_content_block_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id", "course_id"],
            ["course_enrollments.id", "course_enrollments.course_id"],
            name=op.f("fk_content_block_progress_enrollment_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_block_progress")),
        sa.UniqueConstraint(
            "enrollment_id",
            "content_block_id",
            name=op.f("uq_content_block_progress_enrollment_id_content_block_id"),
        ),
    )
    op.create_index(
        op.f("ix_content_block_progress_content_block_id"),
        "content_block_progress",
        ["content_block_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_content_block_progress_content_block_id"),
        table_name="content_block_progress",
    )
    op.drop_table("content_block_progress")
    op.drop_index(
        op.f("ix_content_block_links_content_block_id_position"),
        table_name="content_block_links",
    )
    op.drop_table("content_block_links")
    op.drop_index(
        op.f("ix_content_blocks_topic_id_tier_position"), table_name="content_blocks"
    )
    op.drop_table("content_blocks")
