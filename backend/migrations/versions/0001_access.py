"""Access, profiles, operation counters and append-only audit history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_access"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "operation_limits",
        sa.Column("operation", sa.String(), nullable=False),
        sa.Column("subject_hash", sa.LargeBinary(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("failures", sa.Integer(), server_default="0", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "operation IN ('login', 'reset', 'join')",
            name=op.f("ck_operation_limits_operation"),
        ),
        sa.CheckConstraint(
            "expires_at > window_start", name=op.f("ck_operation_limits_expiry")
        ),
        sa.CheckConstraint("failures >= 0", name=op.f("ck_operation_limits_failures")),
        sa.CheckConstraint(
            "octet_length(subject_hash) = 32",
            name=op.f("ck_operation_limits_subject_hash"),
        ),
        sa.PrimaryKeyConstraint(
            "operation",
            "subject_hash",
            "window_start",
            name=op.f("pk_operation_limits"),
        ),
    )
    op.create_index(
        op.f("ix_operation_limits_expires_at"),
        "operation_limits",
        ["expires_at"],
        unique=False,
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("first_name", sa.Text(), nullable=False),
        sa.Column("last_name", sa.Text(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("status", sa.String(), server_default="active", nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.CheckConstraint(
            "(password_hash IS NOT NULL AND btrim(password_hash) <> '') OR (role = 'teacher' AND email_verified_at IS NULL AND password_hash IS NULL)",
            name=op.f("ck_users_password"),
        ),
        sa.CheckConstraint(
            "email = lower(btrim(email)) AND email <> '' AND email !~ '[[:space:]]'",
            name=op.f("ck_users_normalized_email"),
        ),
        sa.CheckConstraint(
            "role IN ('student', 'teacher', 'admin')", name=op.f("ck_users_role")
        ),
        sa.CheckConstraint(
            "status IN ('active', 'blocked')", name=op.f("ck_users_status")
        ),
        sa.CheckConstraint(
            "updated_at >= created_at", name=op.f("ck_users_updated_at")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_index(
        op.f("ix_users_role_status"), "users", ["role", "status"], unique=False
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column(
            "old_data",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "new_data",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.CheckConstraint("btrim(action) <> ''", name=op.f("ck_audit_logs_action")),
        sa.CheckConstraint(
            "btrim(entity_type) <> ''", name=op.f("ck_audit_logs_entity_type")
        ),
        sa.CheckConstraint(
            "jsonb_typeof(new_data) = 'object'", name=op.f("ck_audit_logs_new_data")
        ),
        sa.CheckConstraint(
            "jsonb_typeof(old_data) = 'object'", name=op.f("ck_audit_logs_old_data")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_audit_logs_user_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(
        op.f("ix_audit_logs_created_at"), "audit_logs", ["created_at"], unique=False
    )
    op.create_index(
        op.f("ix_audit_logs_entity_type_entity_id_created_at"),
        "audit_logs",
        ["entity_type", "entity_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_audit_logs_user_id_created_at"),
        "audit_logs",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "email_verification_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("purpose", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "purpose IN ('verify_email', 'set_password')",
            name=op.f("ck_email_verification_tokens_purpose"),
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_email_verification_tokens_expiry")
        ),
        sa.CheckConstraint(
            "octet_length(token_hash) = 32",
            name=op.f("ck_email_verification_tokens_token_hash"),
        ),
        sa.CheckConstraint(
            "used_at >= created_at AND used_at < expires_at",
            name=op.f("ck_email_verification_tokens_used_at"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_email_verification_tokens_user_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_verification_tokens")),
        sa.UniqueConstraint(
            "token_hash", name=op.f("uq_email_verification_tokens_token_hash")
        ),
    )
    op.create_index(
        op.f("ix_email_verification_tokens_user_id_purpose_created_at"),
        "email_verification_tokens",
        ["user_id", "purpose", "created_at"],
        unique=False,
    )
    op.create_table(
        "password_reset_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(), nullable=False),
        sa.Column("attempts_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reset_token_hash", sa.LargeBinary(), nullable=True),
        sa.Column("reset_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "attempts_count BETWEEN 0 AND 5",
            name=op.f("ck_password_reset_codes_attempts"),
        ),
        sa.CheckConstraint(
            "created_at <= verified_at AND verified_at < expires_at AND verified_at < reset_expires_at",
            name=op.f("ck_password_reset_codes_verified_at"),
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_password_reset_codes_expiry")
        ),
        sa.CheckConstraint(
            "num_nonnulls(verified_at, reset_token_hash, reset_expires_at) IN (0, 3)",
            name=op.f("ck_password_reset_codes_verification"),
        ),
        sa.CheckConstraint(
            "octet_length(code_hash) = 32",
            name=op.f("ck_password_reset_codes_code_hash"),
        ),
        sa.CheckConstraint(
            "octet_length(reset_token_hash) = 32",
            name=op.f("ck_password_reset_codes_token_hash"),
        ),
        sa.CheckConstraint(
            "used_at IS NULL OR (verified_at IS NOT NULL AND used_at >= verified_at AND used_at < reset_expires_at)",
            name=op.f("ck_password_reset_codes_used_at"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_password_reset_codes_user_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_password_reset_codes")),
        sa.UniqueConstraint(
            "reset_token_hash", name=op.f("uq_password_reset_codes_reset_token_hash")
        ),
    )
    op.create_index(
        op.f("ix_password_reset_codes_user_id_created_at"),
        "password_reset_codes",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "refresh_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("previous_id", sa.Uuid(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("ip", postgresql.INET(), nullable=True),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_refresh_sessions_expiry")
        ),
        sa.CheckConstraint(
            "octet_length(token_hash) = 32", name=op.f("ck_refresh_sessions_token_hash")
        ),
        sa.CheckConstraint(
            "previous_id <> id", name=op.f("ck_refresh_sessions_previous")
        ),
        sa.CheckConstraint(
            "rotated_at IS NULL OR revoked_at IS NOT NULL",
            name=op.f("ck_refresh_sessions_rotation"),
        ),
        sa.ForeignKeyConstraint(
            ["previous_id", "user_id", "family_id"],
            [
                "refresh_sessions.id",
                "refresh_sessions.user_id",
                "refresh_sessions.family_id",
            ],
            name=op.f("fk_refresh_sessions_previous_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_sessions_user_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_sessions")),
        sa.UniqueConstraint(
            "id",
            "user_id",
            "family_id",
            name=op.f("uq_refresh_sessions_id_user_id_family_id"),
        ),
        sa.UniqueConstraint(
            "previous_id", name=op.f("uq_refresh_sessions_previous_id")
        ),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_sessions_token_hash")),
    )
    op.create_index(
        op.f("ix_refresh_sessions_family_id"),
        "refresh_sessions",
        ["family_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_refresh_sessions_user_id_revoked_at"),
        "refresh_sessions",
        ["user_id", "revoked_at"],
        unique=False,
    )
    op.create_index(
        "uq_refresh_sessions_current_family",
        "refresh_sessions",
        ["family_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_table(
        "user_avatars",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.String(), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "mime_type IN ('image/jpeg', 'image/png', 'image/webp')",
            name=op.f("ck_user_avatars_mime_type"),
        ),
        sa.CheckConstraint(
            "file_size BETWEEN 1 AND 5242880", name=op.f("ck_user_avatars_file_size")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_avatars_user_id"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_avatars")),
        sa.UniqueConstraint("storage_path", name=op.f("uq_user_avatars_storage_path")),
        sa.UniqueConstraint("user_id", name=op.f("uq_user_avatars_user_id")),
    )
    op.execute("""
        CREATE FUNCTION reject_audit_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only' USING ERRCODE = '55000';
        END
        $$
    """)
    op.execute("""
        CREATE TRIGGER audit_logs_append_only
        BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_logs
        FOR EACH STATEMENT EXECUTE FUNCTION reject_audit_mutation()
    """)


def downgrade() -> None:
    # Dropping the tables also removes their indexes and triggers.
    op.drop_table("user_avatars")
    op.drop_table("refresh_sessions")
    op.drop_table("password_reset_codes")
    op.drop_table("email_verification_tokens")
    op.drop_table("audit_logs")
    op.drop_table("users")
    op.drop_table("operation_limits")
    op.execute("DROP FUNCTION reject_audit_mutation()")
