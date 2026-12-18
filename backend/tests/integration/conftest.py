import os

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_engine


@pytest.fixture(scope="session")
def db_engine():
    if os.environ.get("RUN_DB_TESTS") != "1":
        pytest.skip("Use scripts/test-db.sh for isolated PostgreSQL tests")

    url = settings.sqlalchemy_url
    if (
        settings.app_env != "test"
        or settings.database_url is not None
        or url.host != "db-test"
        or url.port != 5432
        or url.database != "adaptive_test"
        or url.username != "adaptive_test"
    ):
        pytest.fail("Refusing to run outside the isolated test database")

    engine = get_engine()
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT current_database()")) == "adaptive_test"
        assert conn.dialect.server_version_info >= (16,)
    yield engine
    engine.dispose()


@pytest.fixture
def db(db_engine):
    with Session(db_engine) as session:
        yield session
        session.rollback()


@pytest.fixture
def browser(db, monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    from app.api.v1 import auth_common
    from app.core.config import settings
    from app.main import app
    from app.services import mail

    factory = sessionmaker(
        db.connection(),
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
        autoflush=False,
    )
    monkeypatch.setattr(auth_common, "get_session_factory", lambda: factory)
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_from", "sender@example.com")
    inbox = []
    monkeypatch.setattr(mail, "send", lambda *args: inbox.append(args))
    with TestClient(app, base_url="http://localhost:8080/api/v1/") as client:
        client.headers["origin"] = "http://localhost:8080"
        assert client.get("auth/csrf").status_code == 204
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        yield client, inbox


@pytest.fixture
def authorize(db, browser):
    from app.core.csrf import signed_token
    from app.services.sessions import issue

    def bind(user):
        c, _ = browser
        access, _raw, sid = issue(db, user, None)
        c.headers["Authorization"] = "Bearer " + access
        c.headers["X-CSRF-Token"] = signed_token(sid)
        c.cookies.set(
            "csrf_token", c.headers["X-CSRF-Token"], domain="localhost.local", path="/"
        )
        return sid

    return bind


@pytest.fixture
def signed_in(browser, db):
    from secrets import token_urlsafe

    from app.core.security import hash_password
    from app.models import User
    from app.models.common import utc_now

    c, _ = browser
    data = {"email": "member@example.com", "password": token_urlsafe()}
    db.add(
        User(
            email=data["email"],
            password_hash=hash_password(data["password"]),
            role="student",
            email_verified_at=utc_now(),
            first_name="A",
            last_name="B",
        )
    )
    db.flush()
    result = c.post("auth/login", json=data)
    assert result.status_code == 200
    assert "refresh_token" not in result.text
    assert "HttpOnly" in result.headers["set-cookie"]
    c.headers["Authorization"] = "Bearer " + result.json()["access_token"]
    c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
    return data


@pytest.fixture
def make_user(db):
    from uuid import uuid4

    from app.models import User
    from app.models.common import utc_now

    def create(role):
        user = User(
            email=f"{uuid4()}@example.com",
            first_name="Имя",
            last_name="Фамилия",
            role=role,
            password_hash="test",
            email_verified_at=utc_now(),
        )
        db.add(user)
        db.flush()
        return user

    return create


@pytest.fixture
def teacher(make_user, authorize):
    owner = make_user("teacher")
    authorize(owner)
    return owner
