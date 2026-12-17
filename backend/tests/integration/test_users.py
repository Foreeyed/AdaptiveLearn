from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models import User
from app.models.common import utc_now
from app.services.sessions import authenticate, issue


def account(db, role):
    actor = User(
        email=f"{uuid4()}@example.com",
        role=role,
        first_name="A",
        last_name="B",
        password_hash="test",
        email_verified_at=utc_now(),
    )
    db.add(actor)
    db.flush()
    return actor


def test_sessions(browser, db, signed_in):
    c, _ = browser
    assert c.get("users/me").json()["email"] == signed_in["email"]
    assert c.get("users/me/sessions?page_size=101").status_code == 422
    _, _, foreign = issue(db, account(db, "teacher"), None)
    assert c.delete(f"users/me/sessions/{foreign}").status_code == 404
    before = c.get("users/me/sessions").json()
    assert before["pagination"]["total"] == 1
    row = before["data"][0]
    assert row["is_current"] and "ip" not in row
    assert c.post("auth/refresh").status_code == 200
    assert c.get("users/me/sessions").json() == before
    assert c.delete("users/me/sessions/" + row["id"]).status_code == 204
    assert c.get("users/me").status_code == 401


def test_admin_access(browser, db, authorize):
    c, _ = browser
    actor = account(db, "admin")
    authorize(actor)
    own = f"admin/users/{actor.id}"
    assert c.post(own + "/block").status_code == 409
    assert c.patch(own + "/role", json={"role": "student"}).status_code == 409
    other = account(db, "teacher")
    access, _, _ = issue(db, other, None)
    path = f"admin/users/{other.id}"
    assert c.post(path + "/block").json()["status"] == "blocked"
    with pytest.raises(HTTPException) as error:
        authenticate(db, access)
    assert error.value.status_code == 403
    assert c.post(path + "/unblock").json()["status"] == "active"
    with pytest.raises(HTTPException) as error:
        authenticate(db, access)
    assert error.value.status_code == 401
    assert c.patch(path + "/role", json={"role": "admin"}).json()["role"] == "admin"
    assert c.patch(path + "/role", json={"role": "other"}).status_code == 422
