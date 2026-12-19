"""Administrative backup journal (C12)."""

import sqlalchemy as sa
from alembic import op

revision = "0011_backups"
down_revision = "0010_completion"


def upgrade():
    op.create_table(
        "backup_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("backup_path", sa.Text(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("file_size", sa.BigInteger()),
        sa.Column("backup_type", sa.String(), nullable=False),
        sa.Column(
            "created_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        ),
        sa.Column("checksum", sa.LargeBinary()),
        sa.Column("alembic_revision", sa.Text(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("error_message", sa.Text()),
        sa.CheckConstraint(
            "backup_type IN ('automatic','manual') AND (backup_type='automatic' OR created_by IS NOT NULL)",
            name="author",
        ),
        sa.CheckConstraint(
            "status IN ('running','succeeded','verified','failed') AND (status='running')=(finished_at IS NULL) AND (finished_at IS NULL OR finished_at>=started_at)",
            name="state",
        ),
        sa.CheckConstraint(
            "status NOT IN ('succeeded','verified') OR (file_size IS NOT NULL AND file_size>0 AND checksum IS NOT NULL AND octet_length(checksum)=32)",
            name="file",
        ),
        sa.CheckConstraint(
            "(status!='verified' OR verified_at IS NOT NULL) AND (status!='failed' OR (error_message IS NOT NULL AND btrim(error_message)<>''))",
            name="result",
        ),
    )
    op.create_index("ix_backup_logs_started_at", "backup_logs", ["started_at"])
    op.create_index(
        "ix_backup_logs_status_started_at", "backup_logs", ["status", "started_at"]
    )


def downgrade():
    op.drop_table("backup_logs")
