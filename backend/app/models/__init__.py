"""Import every domain here so Alembic sees all mapped tables."""

from app.models.assessment import Question, QuestionOption, TestConfig, TestTopicConfig
from app.models.audit import AuditLog
from app.models.auth import (
    EmailVerificationToken,
    OperationLimit,
    PasswordResetCode,
    RefreshSession,
)
from app.models.courses import Course, Enrollment, Invitation, Prerequisite, Topic
from app.models.users import User, UserAvatar

__all__ = [
    "AuditLog",
    "Course",
    "EmailVerificationToken",
    "Enrollment",
    "Invitation",
    "OperationLimit",
    "PasswordResetCode",
    "Prerequisite",
    "Question",
    "QuestionOption",
    "RefreshSession",
    "TestConfig",
    "TestTopicConfig",
    "Topic",
    "User",
    "UserAvatar",
]
