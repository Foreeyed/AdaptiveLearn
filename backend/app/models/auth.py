from ipaddress import IPv4Address, IPv6Address
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.common import Entity, Timestamp, user_fk


class RefreshSession(Entity, Base):
    __tablename__ = "refresh_sessions"
    __table_args__ = (
        UniqueConstraint("id", "user_id", "family_id"),
        ForeignKeyConstraint(
            ["previous_id", "user_id", "family_id"],
            [
                "refresh_sessions.id",
                "refresh_sessions.user_id",
                "refresh_sessions.family_id",
            ],
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        CheckConstraint("previous_id <> id", name="previous"),
        CheckConstraint("octet_length(token_hash) = 32", name="token_hash"),
        CheckConstraint("expires_at > created_at", name="expiry"),
        CheckConstraint(
            "rotated_at IS NULL OR revoked_at IS NOT NULL", name="rotation"
        ),
        Index(None, "user_id", "revoked_at"),
        Index(None, "family_id"),
        Index(
            "uq_refresh_sessions_current_family",
            "family_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(user_fk())
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    family_id: Mapped[UUID]
    previous_id: Mapped[UUID | None] = mapped_column(unique=True)
    expires_at: Mapped[Timestamp]
    revoked_at: Mapped[Timestamp | None]
    rotated_at: Mapped[Timestamp | None]
    user_agent: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)


class EmailVerificationToken(Entity, Base):
    __tablename__ = "email_verification_tokens"
    __table_args__ = (
        CheckConstraint("purpose IN ('verify_email', 'set_password')", name="purpose"),
        CheckConstraint("octet_length(token_hash) = 32", name="token_hash"),
        CheckConstraint("expires_at > created_at", name="expiry"),
        CheckConstraint(
            "used_at >= created_at AND used_at < expires_at", name="used_at"
        ),
        Index(None, "user_id", "purpose", "created_at"),
    )

    user_id: Mapped[UUID] = mapped_column(user_fk())
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    purpose: Mapped[str] = mapped_column(String)
    expires_at: Mapped[Timestamp]
    used_at: Mapped[Timestamp | None]


class PasswordResetCode(Entity, Base):
    __tablename__ = "password_reset_codes"
    __table_args__ = (
        CheckConstraint("attempts_count BETWEEN 0 AND 5", name="attempts"),
        CheckConstraint("octet_length(code_hash) = 32", name="code_hash"),
        CheckConstraint("octet_length(reset_token_hash) = 32", name="token_hash"),
        CheckConstraint("expires_at > created_at", name="expiry"),
        CheckConstraint(
            "num_nonnulls(verified_at, reset_token_hash, reset_expires_at) IN (0, 3)",
            name="verification",
        ),
        CheckConstraint(
            "created_at <= verified_at AND verified_at < expires_at "
            "AND verified_at < reset_expires_at",
            name="verified_at",
        ),
        CheckConstraint(
            "used_at IS NULL OR (verified_at IS NOT NULL "
            "AND used_at >= verified_at AND used_at < reset_expires_at)",
            name="used_at",
        ),
        Index(None, "user_id", "created_at"),
    )

    user_id: Mapped[UUID] = mapped_column(user_fk())
    code_hash: Mapped[bytes]
    attempts_count: Mapped[int] = mapped_column(server_default="0")
    expires_at: Mapped[Timestamp]
    verified_at: Mapped[Timestamp | None]
    reset_token_hash: Mapped[bytes | None] = mapped_column(unique=True)
    reset_expires_at: Mapped[Timestamp | None]
    used_at: Mapped[Timestamp | None]


class OperationLimit(Base):
    __tablename__ = "operation_limits"
    __table_args__ = (
        CheckConstraint("operation IN ('login', 'reset', 'join')", name="operation"),
        CheckConstraint("octet_length(subject_hash) = 32", name="subject_hash"),
        CheckConstraint("failures >= 0", name="failures"),
        CheckConstraint("expires_at > window_start", name="expiry"),
        Index(None, "expires_at"),
    )

    operation: Mapped[str] = mapped_column(String, primary_key=True)
    subject_hash: Mapped[bytes] = mapped_column(primary_key=True)
    window_start: Mapped[Timestamp] = mapped_column(primary_key=True)
    failures: Mapped[int] = mapped_column(server_default="0")
    expires_at: Mapped[Timestamp]
