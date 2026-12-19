import logging
from typing import Self

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core import database


class _FakeConnection:
    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, statement: object) -> None:
        return None


class _FakeEngine:
    def connect(self) -> _FakeConnection:
        return _FakeConnection()


class _BrokenEngine:
    def connect(self) -> _FakeConnection:
        raise SQLAlchemyError("password=secret postgresql://user:secret@db/app")


def test_check_database_connection_returns_true(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(database, "get_engine", lambda: _FakeEngine())

    assert database.check_database_connection() is True


def test_check_database_connection_returns_false_without_leaking_details(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(database, "get_engine", lambda: _BrokenEngine())
    caplog.set_level(logging.WARNING)

    assert database.check_database_connection() is False

    assert "Database readiness check failed" in caplog.text
    assert "SQLAlchemyError" in caplog.text
    assert "secret" not in caplog.text
    assert "postgresql://" not in caplog.text
