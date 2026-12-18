"""Stage 3: courses course_enrollments course_invitation_codes."""

import sqlalchemy as sa
from alembic import op

revision = "0002_courses"
down_revision = "0001_access"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "courses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(), server_default="draft", nullable=False),
        sa.Column(
            "mastery_threshold",
            sa.Numeric(precision=5, scale=2),
            server_default="80",
            nullable=False,
        ),
        sa.Column(
            "exam_threshold",
            sa.Numeric(precision=5, scale=2),
            server_default="70",
            nullable=False,
        ),
        sa.Column(
            "curriculum_version", sa.BigInteger(), server_default="1", nullable=False
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.CheckConstraint(
            "(status='archived') = (archived_at IS NOT NULL)",
            name=op.f("ck_courses_archive"),
        ),
        sa.CheckConstraint("btrim(title) <> ''", name=op.f("ck_courses_title")),
        sa.CheckConstraint(
            "status IN ('draft','active','suspended','archived')",
            name=op.f("ck_courses_status"),
        ),
        sa.CheckConstraint("curriculum_version >= 1", name=op.f("ck_courses_version")),
        sa.CheckConstraint(
            "mastery_threshold BETWEEN 50 AND 100 AND exam_threshold BETWEEN 0 AND 100",
            name=op.f("ck_courses_thresholds"),
        ),
        sa.CheckConstraint(
            "updated_at >= created_at", name=op.f("ck_courses_updated_at")
        ),
        sa.ForeignKeyConstraint(
            ["teacher_id"],
            ["users.id"],
            name=op.f("fk_courses_teacher_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_courses")),
    )
    op.create_index(
        op.f("ix_courses_teacher_id_status"),
        "courses",
        ["teacher_id", "status"],
        unique=False,
    )
    op.create_table(
        "course_enrollments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(), server_default="active", nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_by", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejoin_allowed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(status='active' AND revoked_at IS NULL AND revoked_by IS NULL) OR (status='revoked' AND revoked_at IS NOT NULL AND revoked_by IS NOT NULL AND revoked_at>=joined_at)",
            name=op.f("ck_course_enrollments_status"),
        ),
        sa.CheckConstraint(
            "rejoin_allowed_at IS NULL OR (status='revoked' AND revoked_by<>student_id AND rejoin_allowed_at>=revoked_at)",
            name=op.f("ck_course_enrollments_permission"),
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_course_enrollments_course_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by"],
            ["users.id"],
            name=op.f("fk_course_enrollments_revoked_by"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["users.id"],
            name=op.f("fk_course_enrollments_student_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_enrollments")),
        sa.UniqueConstraint(
            "course_id",
            "student_id",
            name=op.f("uq_course_enrollments_course_id_student_id"),
        ),
        sa.UniqueConstraint(
            "id", "course_id", name=op.f("uq_course_enrollments_id_course_id")
        ),
    )
    op.create_index(
        op.f("ix_course_enrollments_course_id_status"),
        "course_enrollments",
        ["course_id", "status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_course_enrollments_student_id_status"),
        "course_enrollments",
        ["student_id", "status"],
        unique=False,
    )
    op.create_table(
        "course_invitation_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("max_uses", sa.Integer(), nullable=False),
        sa.Column("uses_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint(
            "expires_at>created_at", name=op.f("ck_course_invitation_codes_expiry")
        ),
        sa.CheckConstraint(
            "max_uses>0 AND uses_count BETWEEN 0 AND max_uses",
            name=op.f("ck_course_invitation_codes_uses"),
        ),
        sa.CheckConstraint(
            "octet_length(code_hash)=32", name=op.f("ck_course_invitation_codes_hash")
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_course_invitation_codes_course_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_invitation_codes")),
        sa.UniqueConstraint(
            "code_hash", name=op.f("uq_course_invitation_codes_code_hash")
        ),
    )
    op.create_index(
        op.f("ix_course_invitation_codes_course_id_is_active"),
        "course_invitation_codes",
        ["course_id", "is_active"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_course_invitation_codes_course_id_is_active"),
        table_name="course_invitation_codes",
    )
    op.drop_table("course_invitation_codes")
    op.drop_index(
        op.f("ix_course_enrollments_student_id_status"), table_name="course_enrollments"
    )
    op.drop_index(
        op.f("ix_course_enrollments_course_id_status"), table_name="course_enrollments"
    )
    op.drop_table("course_enrollments")
    op.drop_index(op.f("ix_courses_teacher_id_status"), table_name="courses")
    op.drop_table("courses")
