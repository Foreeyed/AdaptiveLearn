from secrets import token_urlsafe

from sqlalchemy import select

from app.models import User


def test_registration(browser, db):
    c, mail = browser
    data = {
        "email": " Student@Example.com ",
        "first_name": "Анна",
        "last_name": "А",
        "password": token_urlsafe(),
    }
    assert c.post("auth/register", json=data | {"role": "admin"}).status_code == 422
    assert (
        c.post(
            "auth/register", json=data, headers={"Origin": "https://other.example"}
        ).status_code
        == 403
    )
    result = c.post("auth/register", json=data)
    assert result.status_code == 202 and result.headers["cache-control"] == "no-store"
    assert (
        c.post("auth/register", json=data | {"first_name": "Б"}).json() == result.json()
    )
    assert (
        c.post("auth/resend-verification", json={"email": data["email"]}).status_code
        == 202
    )
    assert len(mail) == 1
    email, purpose, token = mail[0]
    assert email == "student@example.com" and purpose == "verify_email"
    assert (
        c.post(
            "auth/set-password", json={"token": token, "new_password": token_urlsafe()}
        ).status_code
        == 400
    )
    for status in (204, 400):
        assert c.post("auth/verify-email", json={"token": token}).status_code == status
    user = db.scalar(select(User).where(User.email == email))
    assert user.first_name == "Анна" and user.email_verified_at


def test_invite(browser, db, authorize):
    from app.models.common import utc_now

    c, mail = browser
    actor = User(
        email="operator@example.com",
        role="student",
        first_name="A",
        last_name="B",
        password_hash="test",
        email_verified_at=utc_now(),
    )
    db.add(actor)
    db.flush()
    authorize(actor)
    data = {
        "role": "teacher",
        "email": "teacher@example.com",
        "first_name": "T",
        "last_name": "A",
    }
    assert c.post("admin/users", json=data).status_code == 403
    actor.role = "admin"
    db.flush()
    result = c.post("admin/users", json=data)
    assert result.status_code == 201
    assert not result.json()["email_verified"]
    assert c.post("admin/users", json=data).status_code == 409
    body = {"token": mail[0][2], "new_password": token_urlsafe()}
    for status in (204, 400):
        assert c.post("auth/set-password", json=body).status_code == status
    assert (
        c.post("admin/users/" + result.json()["id"] + "/resend-invitation").status_code
        == 409
    )
