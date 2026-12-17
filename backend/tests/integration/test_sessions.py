from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models import User
from app.models.common import utc_now
from app.services import sessions as s


def account(db, role="student"):
    user = User(
        email=f"{uuid4()}@example.com",
        password_hash="test",
        email_verified_at=utc_now(),
        role=role,
        first_name="A",
        last_name="B",
    )
    db.add(user)
    db.flush()
    return user


def test_rotation(db):
    user = account(db)
    access, raw, sid = s.issue(db, user, None)
    other, _, _ = s.issue(db, user, None)
    assert s.authenticate(db, access) == (user, sid)
    old = s.lookup(db, raw)
    _, (new, replacement, family) = s.rotate(db, raw, None)
    assert sid == family and s.lookup(db, replacement).expires_at == old.expires_at
    with pytest.raises(HTTPException) as error:
        s.rotate(db, raw, None)
    assert error.value.status_code == 409
    assert s.authenticate(db, new)
    old.rotated_at = utc_now() - timedelta(seconds=6)
    db.flush()
    with pytest.raises(s.RecordedRefusal):
        s.rotate(db, raw, None)
    for token in [access, new, "invalid"]:
        with pytest.raises(HTTPException) as error:
            s.authenticate(db, token)
        assert error.value.status_code == 401
    assert s.authenticate(db, other)


def test_current_status(db):
    user = account(db)
    access, _, _ = s.issue(db, user, None)
    user.status = "blocked"
    db.flush()
    with pytest.raises(HTTPException) as error:
        s.authenticate(db, access)
    assert error.value.status_code == 403


def test_missing_secret(monkeypatch, db):
    from pydantic import SecretStr

    from app.core.config import settings

    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "auth_secret", SecretStr(""))
    with pytest.raises(HTTPException) as error:
        s.key("access")
    assert error.value.status_code == 503
