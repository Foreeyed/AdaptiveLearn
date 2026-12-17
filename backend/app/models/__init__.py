"""Import every domain here so Alembic sees all mapped tables."""

from app.models.audit import AuditLog
from app.models.auth import (
    EmailVerificationToken,
    OperationLimit,
    PasswordResetCode,
    RefreshSession,
)
from app.models.users import User, UserAvatar

__all__ = [
    "AuditLog",
    "EmailVerificationToken",
    "OperationLimit",
    "PasswordResetCode",
    "RefreshSession",
    "User",
    "UserAvatar",
]
