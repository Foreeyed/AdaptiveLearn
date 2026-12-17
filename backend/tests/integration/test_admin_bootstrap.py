from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, event, select
from sqlalchemy.orm import sessionmaker

from app.core.security import verify_password
from app.models import AuditLog, User
from app.services.admin import BootstrapError, create_first_admin


def details():
    return {
        "email": f"{uuid4()}@example.com",
        "first_name": " Анна ",
        "last_name": " Орлова ",
        "password": token_urlsafe(),
        "email_confirmed": True,
    }


@pytest.mark.parametrize(
    "role,status", [("student", "active"), ("admin", "blocked"), ("admin", "active")]
)
def test_never_overwrite(db, role, status):
    args = details()
    email = args["email"] if role == "student" else "another@example.com"
    original = User(
        email=email,
        first_name="A",
        last_name="B",
        role=role,
        status=status,
        password_hash="unchanged",
    )
    db.add(original)
    db.flush()
    sessions = sessionmaker(db.connection(), join_transaction_mode="create_savepoint")
    with pytest.raises(
        BootstrapError, match="занят" if role == "student" else "существует"
    ):
        create_first_admin(sessions, **args)
    db.refresh(original)
    assert (original.role, original.status, original.password_hash) == (
        role,
        status,
        "unchanged",
    )
    assert (
        db.scalar(
            select(User.id).where(User.role == "admin", User.email == args["email"])
        )
        is None
    )


def test_audit_failure_rolls_back_user(db):
    args = details()
    sessions = sessionmaker(db.connection(), join_transaction_mode="create_savepoint")

    def fail_audit(mapper, connection, target):
        raise RuntimeError("audit failure")

    event.listen(AuditLog, "before_insert", fail_audit)
    try:
        with pytest.raises(RuntimeError, match="audit failure"):
            create_first_admin(sessions, **args)
    finally:
        event.remove(AuditLog, "before_insert", fail_audit)
    assert db.scalar(select(User.id).where(User.email == args["email"])) is None


def test_concurrent_bootstrap(db_engine):
    sessions = sessionmaker(db_engine)
    barrier = Barrier(2, timeout=10)
    requests = [details(), details()]

    def attempt(args):
        try:
            barrier.wait()
            create_first_admin(sessions, **args)
            return True
        except BootstrapError as exc:
            assert "уже существует" in str(exc)
            return False

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt, requests))
        assert outcomes.count(True) == 1
        winner = requests[outcomes.index(True)]
        with sessions() as session:
            admin = session.scalars(select(User).where(User.role == "admin")).one()
            assert admin.email == winner["email"]
            assert (admin.first_name, admin.last_name) == ("Анна", "Орлова")
            assert (
                admin.email_verified_at
                and admin.status == "active"
                and not admin.is_demo
            )
            assert verify_password(winner["password"], admin.password_hash)
            audit = session.scalars(
                select(AuditLog).where(AuditLog.entity_id == admin.id)
            ).one()
            assert audit.action == "admin.bootstrap" and audit.user_id is None
            assert audit.new_data == {"role": "admin", "status": "active"}
            assert audit.old_data is None
    finally:
        with sessions.begin() as session:
            session.execute(
                delete(User).where(User.email.in_([r["email"] for r in requests]))
            )
