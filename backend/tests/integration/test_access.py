from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, inspect, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models import (
    AuditLog,
    EmailVerificationToken,
    OperationLimit,
    PasswordResetCode,
    RefreshSession,
    User,
    UserAvatar,
)
from app.models.common import utc_now


def user(**fields):
    defaults = {
        "first_name": "Test",
        "last_name": "Student",
        "role": "student",
        "email": f"{uuid4()}@example.test",
        "password_hash": "test-hash",
    }
    return User(**(defaults | fields))


@pytest.fixture
def student(db):
    student = user()
    db.add(student)
    db.flush()
    return student


def rejected(db, obj, constraint):
    with pytest.raises(IntegrityError) as error, db.begin_nested():
        db.add(obj)
        db.flush()
    assert error.value.orig.diag.constraint_name == constraint


def test_schema_matches_declared_constraints(db_engine):
    schema = inspect(db_engine)
    assert set(schema.get_table_names()) == set(Base.metadata.tables) | {
        "alembic_version"
    }
    for table in Base.metadata.sorted_tables:
        checks = schema.get_check_constraints(table.name)
        assert {c["name"] for c in checks} == {
            c.name for c in table.constraints if c.name.startswith("ck_")
        }
        for fk in schema.get_foreign_keys(table.name):
            assert fk["options"]["ondelete"] == fk["options"]["onupdate"] == "RESTRICT"


def test_user_defaults_and_email_uniqueness(db, student):
    assert student.id.version == 4
    assert student.created_at.tzinfo and student.updated_at >= student.created_at
    assert student.status == "active" and not student.is_demo
    rejected(db, user(email=student.email), "uq_users_email")
    db.add(user(role="teacher", password_hash=None))
    db.flush()


@pytest.mark.parametrize(
    ("fields", "rule"),
    [
        ({"email": "Upper@example.test"}, "normalized_email"),
        ({"email": " a@example.test"}, "normalized_email"),
        ({"email": ""}, "normalized_email"),
        ({"role": "other"}, "role"),
        ({"status": "suspended"}, "status"),
        ({"password_hash": None}, "password"),
        (
            {"role": "teacher", "email_verified_at": utc_now(), "password_hash": None},
            "password",
        ),
        ({"updated_at": utc_now() - timedelta(days=1)}, "updated_at"),
    ],
)
def test_user_checks(db, fields, rule):
    rejected(db, user(**fields), f"ck_users_{rule}")


def session_row(student_id, family, **fields):
    defaults = {
        "user_id": student_id,
        "family_id": family,
        "token_hash": uuid4().bytes * 2,
        "expires_at": utc_now() + timedelta(days=7),
    }
    return RefreshSession(**(defaults | fields))


def test_refresh_lineage(db, student):
    family = uuid4()
    parent = session_row(student.id, family)
    other = user()
    db.add_all([parent, other])
    db.flush()
    rejected(db, session_row(student.id, family), "uq_refresh_sessions_current_family")
    rejected(
        db,
        session_row(student.id, uuid4(), rotated_at=utc_now()),
        "ck_refresh_sessions_rotation",
    )
    rejected(
        db,
        session_row(student.id, uuid4(), token_hash=b"x"),
        "ck_refresh_sessions_token_hash",
    )
    parent.revoked_at = parent.rotated_at = utc_now()
    db.flush()
    for owner, group in [(other.id, family), (student.id, uuid4())]:
        rejected(
            db,
            session_row(owner, group, previous_id=parent.id),
            "fk_refresh_sessions_previous_id",
        )
    child = session_row(student.id, family, previous_id=parent.id)
    db.add(child)
    db.flush()
    rejected(
        db,
        session_row(student.id, family, previous_id=parent.id, revoked_at=utc_now()),
        "uq_refresh_sessions_previous_id",
    )


def test_two_connections_cannot_create_two_successors(db_engine):
    family = uuid4()
    with Session(db_engine) as db, db.begin():
        owner = user()
        db.add(owner)
        db.flush()
        parent = session_row(owner.id, family, revoked_at=utc_now())
        db.add(parent)
        db.flush()
        user_id, parent_id = owner.id, parent.id

    barrier = Barrier(2)

    def try_insert():
        try:
            with Session(db_engine) as db, db.begin():
                db.execute(text("SET LOCAL lock_timeout = '5s'"))
                db.add(session_row(user_id, family, previous_id=parent_id))
                barrier.wait(timeout=10)
                db.flush()
        except IntegrityError as exc:
            assert exc.orig.diag.constraint_name in {
                "uq_refresh_sessions_previous_id",
                "uq_refresh_sessions_current_family",
            }
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(try_insert) for _ in range(2)]
        assert sorted(f.result() for f in futures) == [False, True]


def test_verification_purposes_and_expiry(db, student):
    now = utc_now()
    values = {
        "user_id": student.id,
        "created_at": now,
        "expires_at": now + timedelta(minutes=10),
        "token_hash": b"v" * 32,
        "purpose": "verify_email",
    }
    for patch, rule in [
        ({"token_hash": b"x"}, "token_hash"),
        ({"purpose": "other"}, "purpose"),
        ({"expires_at": now}, "expiry"),
        ({"used_at": values["expires_at"]}, "used_at"),
    ]:
        rejected(
            db,
            EmailVerificationToken(**(values | patch)),
            "ck_email_verification_tokens_" + rule,
        )
    token = EmailVerificationToken(**values)
    db.add(token)
    db.flush()
    consume = (
        update(EmailVerificationToken)
        .where(
            EmailVerificationToken.id == token.id,
            EmailVerificationToken.purpose == "verify_email",
            EmailVerificationToken.used_at.is_(None),
            EmailVerificationToken.expires_at > now,
        )
        .values(used_at=now)
    )
    assert db.execute(consume).rowcount == 1
    assert db.execute(consume).rowcount == 0
    rejected(
        db,
        EmailVerificationToken(**(values | {"purpose": "set_password"})),
        "uq_email_verification_tokens_token_hash",
    )


def test_reset_verification_and_consumption(db, student):
    now = utc_now()
    values = {
        "user_id": student.id,
        "code_hash": b"c" * 32,
        "created_at": now,
        "expires_at": now + timedelta(minutes=10),
    }
    verified = {
        "verified_at": now,
        "reset_token_hash": b"r" * 32,
        "reset_expires_at": now + timedelta(minutes=5),
    }
    for patch, rule in [
        ({"attempts_count": -1}, "attempts"),
        ({"attempts_count": 6}, "attempts"),
        ({"verified_at": now}, "verification"),
        ({"used_at": now}, "used_at"),
        (verified | {"reset_expires_at": now}, "verified_at"),
        (verified | {"used_at": verified["reset_expires_at"]}, "used_at"),
    ]:
        rejected(
            db, PasswordResetCode(**(values | patch)), "ck_password_reset_codes_" + rule
        )
    code = PasswordResetCode(**values, **verified, attempts_count=5)
    db.add(code)
    db.flush()
    rejected(
        db,
        PasswordResetCode(**values, **verified),
        "uq_password_reset_codes_reset_token_hash",
    )
    consume = (
        update(PasswordResetCode)
        .where(PasswordResetCode.id == code.id, PasswordResetCode.used_at.is_(None))
        .values(used_at=now)
    )
    assert db.execute(consume).rowcount == 1
    assert db.execute(consume).rowcount == 0


def test_avatar_size_type_uniqueness_and_restrict(db, student):
    values = {
        "user_id": student.id,
        "storage_path": "avatars/test",
        "file_size": 5242880,
        "mime_type": "image/webp",
    }
    for patch, rule in [
        ({"file_size": 0}, "file_size"),
        ({"file_size": 5242881}, "file_size"),
        ({"mime_type": "image/gif"}, "mime_type"),
    ]:
        rejected(db, UserAvatar(**(values | patch)), "ck_user_avatars_" + rule)
    db.add(UserAvatar(**values))
    db.flush()
    rejected(
        db,
        UserAvatar(**(values | {"storage_path": "other"})),
        "uq_user_avatars_user_id",
    )
    with pytest.raises(IntegrityError) as exc, db.begin_nested():
        db.execute(delete(User).where(User.id == student.id))
    assert exc.value.orig.diag.constraint_name == "fk_user_avatars_user_id"


def test_operation_limit_keys(db):
    now = utc_now()
    values = {
        "operation": "login",
        "subject_hash": b"s" * 32,
        "window_start": now,
        "expires_at": now + timedelta(minutes=15),
    }
    for patch, rule in [
        ({"failures": -1}, "failures"),
        ({"subject_hash": b"x"}, "subject_hash"),
        ({"operation": "other"}, "operation"),
        ({"expires_at": now}, "expiry"),
    ]:
        rejected(db, OperationLimit(**(values | patch)), "ck_operation_limits_" + rule)
    db.add_all(
        [
            OperationLimit(**(values | {"operation": op}))
            for op in ["login", "join", "reset"]
        ]
    )
    db.flush()
    rejected(db, OperationLimit(**values), "pk_operation_limits")


def test_audit_is_append_only(db):
    entry = AuditLog(
        action="created", entity_type="user", new_data={"v": 1}, ip_address="::1"
    )
    db.add(entry)
    db.flush()
    db.refresh(entry)
    assert entry.new_data == {"v": 1} and str(entry.ip_address) == "::1"
    rejected(db, AuditLog(action=" ", entity_type="user"), "ck_audit_logs_action")
    for stmt in [
        "UPDATE audit_logs SET action='changed'",
        "DELETE FROM audit_logs",
        "TRUNCATE audit_logs",
    ]:
        with pytest.raises(DBAPIError) as exc, db.begin_nested():
            db.execute(text(stmt))
        assert exc.value.orig.sqlstate == "55000"
