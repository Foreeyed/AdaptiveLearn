from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, Index, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.common import Entity, Timestamp, user_fk, utc_now


class User(Entity, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "email = lower(btrim(email)) AND email <> '' AND email !~ '[[:space:]]'",
            name="normalized_email",
        ),
        CheckConstraint("role IN ('student', 'teacher', 'admin')", name="role"),
        CheckConstraint("status IN ('active', 'blocked')", name="status"),
        CheckConstraint(
            "(password_hash IS NOT NULL AND btrim(password_hash) <> '') OR "
            "(role = 'teacher' AND email_verified_at IS NULL AND password_hash IS NULL)",
            name="password",
        ),
        CheckConstraint("updated_at >= created_at", name="updated_at"),
        Index(None, "role", "status"),
    )

    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text)
    first_name: Mapped[str] = mapped_column(Text)
    last_name: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, server_default="active")
    email_verified_at: Mapped[Timestamp | None]
    updated_at: Mapped[Timestamp] = mapped_column(default=utc_now, onupdate=utc_now)
    is_demo: Mapped[bool] = mapped_column(server_default=false())


class UserAvatar(Entity, Base):
    __tablename__ = "user_avatars"
    __table_args__ = (
        CheckConstraint(
            "mime_type IN ('image/jpeg', 'image/png', 'image/webp')", name="mime_type"
        ),
        CheckConstraint("file_size BETWEEN 1 AND 5242880", name="file_size"),
    )

    user_id: Mapped[UUID] = mapped_column(user_fk(), unique=True)
    storage_path: Mapped[str] = mapped_column(Text, unique=True)
    mime_type: Mapped[str] = mapped_column(String)
    file_size: Mapped[int] = mapped_column(BigInteger)
