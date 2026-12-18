"""Preserve the first passed final across reviews and re-enrollments."""

import sqlalchemy as sa
from alembic import op

revision = "0010_completion"
down_revision = "0009_learning"


def upgrade():
    op.create_table(
        "course_completions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("enrollment_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("final_exam_attempt_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("final_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "final_score BETWEEN 0 AND 100", name=op.f("ck_course_completions_score")
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["course_enrollments.id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["final_exam_attempt_id", "enrollment_id"],
            ["test_attempts.id", "test_attempts.enrollment_id"],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
    )
    op.execute("""CREATE FUNCTION protect_completion() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        RAISE EXCEPTION 'course completions are immutable';
    END $$""")
    op.execute("""CREATE TRIGGER immutable_completion BEFORE UPDATE OR DELETE ON course_completions
    FOR EACH ROW EXECUTE FUNCTION protect_completion()""")


def downgrade():
    op.drop_table("course_completions")
    op.execute("DROP FUNCTION protect_completion()")
