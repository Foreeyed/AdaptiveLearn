"""Cross-request checks on independent connections to the disposable test cluster."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from secrets import token_urlsafe
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.csrf import signed_token
from app.core.security import hash_password
from app.main import app
from app.models import RefreshSession, User
from app.models.common import utc_now
from app.services import mail, sessions

ORIGIN = "http://localhost:8080"


def client(csrf, access=None, refresh=None):
    c = TestClient(app, base_url=ORIGIN + "/api/v1/")
    c.headers["Origin"] = ORIGIN
    c.headers["X-CSRF-Token"] = csrf
    c.cookies.set("csrf_token", csrf, domain="localhost.local", path="/")
    if access:
        c.headers["Authorization"] = "Bearer " + access
    if refresh:
        c.cookies.set(
            "refresh_token", refresh, domain="localhost.local", path="/api/v1/auth"
        )
    return c


def race(fn):
    barrier = Barrier(2, timeout=10)

    def run(i):
        barrier.wait()
        return fn(i)

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(run, range(2)))


def seed(db, role):
    u = User(
        first_name="Анна",
        last_name="Орлова",
        email=f"{uuid4()}@example.com",
        password_hash=hash_password(token_urlsafe()),
        email_verified_at=utc_now(),
        role=role,
    )
    db.add(u)
    db.flush()
    access, raw, sid = sessions.issue(db, u, None)
    return u.id, access, raw, signed_token(sid)


def test_refresh_race_then_late_reuse(db_engine):
    with Session(db_engine) as db, db.begin():
        _, access, raw, csrf = seed(db, "student")

    def refresh(_):
        with client(csrf, refresh=raw) as c:
            return c.post("auth/refresh")

    results = race(refresh)
    assert sorted(r.status_code for r in results) == [200, 409]
    assert all("set-cookie" not in r.headers for r in results if r.status_code == 409)
    with client(csrf, access) as c:
        assert c.get("users/me").status_code == 200
        with Session(db_engine) as db, db.begin():
            sessions.lookup(db, raw).rotated_at = utc_now() - timedelta(seconds=6)
        assert refresh(0).status_code == 401
        assert c.get("users/me").status_code == 401


def test_admin_race(db_engine):
    with Session(db_engine) as db, db.begin():
        actors = [seed(db, "admin"), seed(db, "admin")]

    def block(i):
        _, access, _, csrf = actors[i]
        with client(csrf, access) as c:
            return c.post(f"admin/users/{actors[1 - i][0]}/block").status_code

    ids = [row[0] for row in actors]
    try:
        assert sorted(race(block)) == [200, 403]
        with Session(db_engine) as db:
            assert (
                len(
                    db.scalars(
                        select(User).where(User.id.in_(ids), User.status == "active")
                    ).all()
                )
                == 1
            )
    finally:
        with Session(db_engine) as db, db.begin():
            db.execute(update(User).where(User.id.in_(ids)).values(role="student"))


def test_register_verify_reset_races(db_engine, monkeypatch):
    inbox = []
    monkeypatch.setattr(mail, "send", lambda *args: inbox.append(args))
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_from", "sender@example.com")
    identity = {"email": f"{uuid4()}@example.com"}
    login = identity | {"password": token_urlsafe()}
    registration = login | {"first_name": "Анна", "last_name": "Орлова"}

    def post(path, body):
        with client(signed_token()) as c:
            return c.post("auth/" + path, json=body)

    responses = race(lambda _: post("register", registration))
    assert all(r.status_code == 202 for r in responses) and len(inbox) == 1
    assert responses[0].json() == responses[1].json()
    assert post("login", login).status_code == 401
    assert post("verify-email", {"token": inbox[0][2]}).status_code == 204
    assert post("login", login).status_code == 200
    assert post("password/forgot", identity).status_code == 202
    code = identity | {"code": inbox[1][2]}
    results = race(lambda _: post("password/verify", code))
    assert sorted(r.status_code for r in results) == [200, 400]
    proof = next(r.json()["reset_token"] for r in results if r.status_code == 200)
    results = race(
        lambda _: post(
            "password/reset", {"reset_token": proof, "new_password": token_urlsafe()}
        )
    )
    assert sorted(r.status_code for r in results) == [204, 400]
    with Session(db_engine) as db:
        assert not db.scalar(
            select(RefreshSession.id)
            .join(User)
            .where(User.email == identity["email"], RefreshSession.revoked_at.is_(None))
        )


def test_reissue_and_expiry(browser, db):
    from app.models import EmailVerificationToken

    c, inbox = browser
    identity = {"email": "resend@example.com"}
    body = identity | {"password": token_urlsafe(), "first_name": "А", "last_name": "Б"}
    assert c.post("auth/register", json=body).status_code == 202

    def age(index, expired=False):
        link = db.scalar(
            select(EmailVerificationToken).where(
                EmailVerificationToken.token_hash == sessions.digest(inbox[index][2])
            )
        )
        link.created_at -= timedelta(days=2)
        if expired:
            link.expires_at = utc_now() - timedelta(hours=1)
        db.flush()

    age(0)
    assert c.post("auth/resend-verification", json=identity).status_code == 202
    assert len(inbox) == 2
    age(1, True)
    for entry in inbox:
        assert c.post("auth/verify-email", json={"token": entry[2]}).status_code == 400


def test_missing_origin_and_secret_redaction(browser):
    c, _ = browser
    del c.headers["origin"]
    assert c.post("auth/logout").status_code == 403
    c.headers["Origin"] = ORIGIN
    secret = token_urlsafe()
    result = c.post(
        "auth/login", json={"email": "bad-address", "password": secret, "token": secret}
    )
    assert result.status_code == 422 and secret not in result.text
    assert result.headers["cache-control"] == "no-store"


def test_expired_family_denies_both_tokens(browser, signed_in, db):
    c, _ = browser
    row = sessions.lookup(db, c.cookies["refresh_token"])
    row.created_at -= timedelta(days=8)
    row.expires_at = utc_now() - timedelta(minutes=1)
    db.flush()
    assert c.get("users/me").status_code == 401
    assert c.post("auth/refresh").status_code == 401


def test_expired_jwt_and_unrelated_csrf(browser, signed_in):
    import jwt

    c, _ = browser
    token = c.headers["Authorization"].split()[1]
    claims = jwt.decode(token, sessions.key("access"), algorithms=["HS256"])
    claims["iat"] -= 901
    claims["exp"] -= 901
    expired = jwt.encode(claims, sessions.key("access"), algorithm="HS256")
    assert (
        c.get("users/me", headers={"Authorization": "Bearer " + expired}).status_code
        == 401
    )
    other = signed_token(uuid4())
    c.cookies.set("csrf_token", other, domain="localhost.local", path="/")
    c.headers["X-CSRF-Token"] = other
    assert c.post("auth/refresh").status_code == 403
    assert c.post("auth/logout-all").status_code == 403
    assert c.get("users/me").status_code == 200


def test_renew_code_closes_old_proof(browser, signed_in, db):
    from app.models import PasswordResetCode

    c, inbox = browser
    identity = {"email": signed_in["email"]}
    assert c.post("auth/password/forgot", json=identity).status_code == 202
    result = c.post("auth/password/verify", json=identity | {"code": inbox[0][2]})
    token = result.json()["reset_token"]
    row = db.scalar(
        select(PasswordResetCode).where(
            PasswordResetCode.reset_token_hash == sessions.digest(token)
        )
    )
    row.created_at -= timedelta(minutes=2)
    db.flush()
    assert c.post("auth/password/forgot", json=identity).status_code == 202
    assert len(inbox) == 2
    assert (
        c.post(
            "auth/password/reset",
            json={"reset_token": token, "new_password": token_urlsafe()},
        ).status_code
        == 400
    )


def test_production_cookies(db, monkeypatch):
    from pydantic import SecretStr
    from sqlalchemy.orm import sessionmaker

    from app.api.v1 import auth_common

    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "auth_secret", SecretStr(token_urlsafe(32)))
    monkeypatch.setattr(settings, "cors_origins", ["https://school.example.com"])
    factory = sessionmaker(db.connection(), join_transaction_mode="create_savepoint")
    monkeypatch.setattr(auth_common, "get_session_factory", lambda: factory)
    password = token_urlsafe()
    email = "production@example.com"
    db.add(
        User(
            email=email,
            first_name="A",
            last_name="B",
            role="student",
            password_hash=hash_password(password),
            email_verified_at=utc_now(),
        )
    )
    db.flush()
    with TestClient(app, base_url="https://school.example.com/api/v1/") as c:
        c.get("auth/csrf")
        c.headers["origin"] = "https://school.example.com"
        c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
        result = c.post("auth/login", json={"email": email, "password": password})
        assert result.status_code == 200
        cookies = result.headers.get_list("set-cookie")
        assert len(cookies) == 2
        for line in cookies:
            assert (
                "Secure" in line and "SameSite=strict" in line and "Domain=" not in line
            )
            if line.startswith("refresh_token="):
                assert "HttpOnly" in line and "Path=/api/v1/auth" in line
            else:
                assert line.startswith("csrf_token=") and "HttpOnly" not in line
