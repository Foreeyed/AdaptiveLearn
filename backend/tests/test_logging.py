import json
import logging
import sys

from app.core.logging import (
    JsonFormatter,
    SensitiveDataFilter,
    redact_text,
)


def _record(message: str, *args: object, **extra: object) -> logging.LogRecord:
    record = logging.LogRecord(
        name="test.logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=args,
        exc_info=None,
    )
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_redact_text_removes_credentials_and_tokens() -> None:
    text = (
        "password=hunter2 "
        "POSTGRES_PASSWORD=hunter3 "
        "DATABASE_URL=postgresql://user:hunter2@db/app "
        "Authorization: Bearer abc.def.ghi "
        "refresh_token='token-value'"
    )

    redacted = redact_text(text)

    assert "hunter2" not in redacted
    assert "hunter3" not in redacted
    assert "abc.def.ghi" not in redacted
    assert "token-value" not in redacted
    assert "***" in redacted


def test_filter_redacts_message_and_extra_fields() -> None:
    record = _record(
        "login password=%s",
        "hunter2",
        password="hunter2",
        token="abc",
        user="alice",
    )

    SensitiveDataFilter().filter(record)

    assert record.msg == "login password=***"
    assert record.args == ()
    assert record.password == "***"
    assert record.token == "***"
    assert record.user == "alice"


def test_json_formatter_emits_valid_json_and_redacts_nested_values() -> None:
    record = _record(
        "request with token=%s",
        "abc",
        context={"password": "hunter2", "database_url": "postgresql://u:p@db/app"},
        items=["Bearer abc.def", "safe"],
    )

    payload = json.loads(JsonFormatter().format(record))

    assert payload["level"] == "INFO"
    assert payload["logger"] == "test.logger"
    assert "abc" not in payload["message"]
    assert payload["context"]["password"] == "***"
    assert payload["context"]["database_url"] == "***"
    assert payload["items"][0] == "Bearer ***"
    assert payload["items"][1] == "safe"


def test_json_formatter_redacts_tracebacks() -> None:
    try:
        raise ValueError("password=hunter2")
    except ValueError:
        exc_info = sys.exc_info()

    record = _record("failed", exc_info=exc_info)

    payload = json.loads(JsonFormatter().format(record))

    assert "hunter2" not in payload["exception"]
    assert "ValueError" in payload["exception"]
