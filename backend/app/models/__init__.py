"""Import every domain here so Alembic sees all mapped tables."""

from app.models.assessment import (
    CsvPreview,
    Question,
    QuestionOption,
    TestConfig,
    TestTopicConfig,
)
from app.models.attempts import Answer, Attempt, Completion, Snapshot, TopicResult
from app.models.audit import AuditLog, BackupLog
from app.models.auth import (
    EmailVerificationToken,
    OperationLimit,
    PasswordResetCode,
    RefreshSession,
)
from app.models.content import (
    Link,
    Material,
    Reading,
    Review,
    Submission,
    Task,
    TaskConfig,
)
from app.models.courses import Course, Enrollment, Invitation, Prerequisite, Topic
from app.models.learning import Assignment, Notification, Plan, PlanItem, PlanLog
from app.models.users import User, UserAvatar

__all__ = [
    "Answer",
    "Assignment",
    "Attempt",
    "AuditLog",
    "BackupLog",
    "Completion",
    "Course",
    "CsvPreview",
    "EmailVerificationToken",
    "Enrollment",
    "Invitation",
    "Link",
    "Material",
    "Notification",
    "OperationLimit",
    "PasswordResetCode",
    "Plan",
    "PlanItem",
    "PlanLog",
    "Prerequisite",
    "Question",
    "QuestionOption",
    "Reading",
    "RefreshSession",
    "Review",
    "Snapshot",
    "Submission",
    "Task",
    "TaskConfig",
    "TestConfig",
    "TestTopicConfig",
    "Topic",
    "TopicResult",
    "User",
    "UserAvatar",
]
