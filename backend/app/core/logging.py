"""Structured JSON logging with secret redaction.

No third-party logging dependency is required: the formatter and filters use
only the standard library, so application logs and Uvicorn logs share the same
safe JSON format.
"""

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

REDACTED = "***"

_SENSITIVE_KEY_NAMES = frozenset(
    {
        "password",
        "passwd",
        "pwd",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "api_key",
        "authorization",
        "cookie",
        "set-cookie",
        "database_url",
        "dsn",
    }
)
_SENSITIVE_KEY_RE = re.compile(
    r"(?i)(password|passwd|pwd|secret|token|api[_-]?key|authorization|cookie|database_url|dsn)"
)

_URL_CREDENTIALS_RE = re.compile(
    r"(?P<scheme>[a-zA-Z][a-zA-Z0-9+.-]*://)(?P<user>[^/\s:@]+):(?P<password>[^@\s]+)@"
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")

_KEY_NAMES = (
    r"[a-z0-9_.-]*(?:password|passwd|pwd|secret|token|access_token|"
    r"refresh_token|api[_-]?key|authorization|cookie|set-cookie|"
    r"database_url|dsn)[a-z0-9_.-]*"
)
_QUOTED_KV_RE = re.compile(
    rf"""(?ix)(?P<prefix>["']?{_KEY_NAMES}["']?\s*[:=]\s*)"""
    r"""(?P<quote>["'])(?P<value>.*?)(?P=quote)"""
)
_UNQUOTED_KV_RE = re.compile(
    rf"""(?ix)(?P<prefix>(?<![\w.-]){_KEY_NAMES}\s*[:=]\s*)"""
    r"""(?P<value>[^\s,;&"']+)"""
)

_RESERVED_RECORD_ATTRS = frozenset(vars(logging.makeLogRecord({})).keys()) | {
    "message",
    "asctime",
    "taskName",
    "color_message",
}


def redact_text(value: str) -> str:
    """Remove credentials, tokens and secret assignments from text."""
    text = _URL_CREDENTIALS_RE.sub(r"\g<scheme>***:***@", value)
    text = _BEARER_RE.sub("Bearer " + REDACTED, text)
    text = _JWT_RE.sub(REDACTED, text)
    text = _QUOTED_KV_RE.sub(
        lambda match: (
            f"{match.group('prefix')}{match.group('quote')}"
            f"{REDACTED}{match.group('quote')}"
        ),
        text,
    )
    text = _UNQUOTED_KV_RE.sub(
        lambda match: f"{match.group('prefix')}{REDACTED}",
        text,
    )
    return text


def _sanitize_value(key: str, value: Any) -> Any:
    if key.lower() in _SENSITIVE_KEY_NAMES or _SENSITIVE_KEY_RE.search(key):
        return REDACTED
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {
            str(item_key): _sanitize_value(str(item_key), item_value)
            for item_key, item_value in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_sanitize_value(key, item) for item in value]
    if isinstance(value, (bool, int, float)) or value is None:
        return value
    return redact_text(str(value))


class SensitiveDataFilter(logging.Filter):
    """Redact secrets from the rendered message and custom record fields."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - malformed log arguments must still be redacted
            message = str(record.msg)
        record.msg = redact_text(message)
        record.args = ()

        for key, value in list(record.__dict__.items()):
            if key not in _RESERVED_RECORD_ATTRS:
                record.__dict__[key] = _sanitize_value(key, value)
        return True


class JsonFormatter(logging.Formatter):
    """Render a log record as a single-line JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        timestamp = (
            datetime.fromtimestamp(record.created, tz=UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )
        payload: dict[str, Any] = {
            "timestamp": timestamp,
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(record.getMessage()),
        }

        for key, value in record.__dict__.items():
            if key in _RESERVED_RECORD_ATTRS:
                continue
            payload[key] = _sanitize_value(key, value)

        if record.exc_info:
            payload["exception"] = redact_text(self.formatException(record.exc_info))
        elif record.exc_text:
            payload["exception"] = redact_text(record.exc_text)

        if record.stack_info:
            payload["stack"] = redact_text(self.formatStack(record.stack_info))

        return json.dumps(payload, ensure_ascii=False, default=str)


def _build_handler() -> logging.StreamHandler:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(SensitiveDataFilter())
    return handler


def configure_logging(level: int = logging.INFO) -> None:
    """Configure application and Uvicorn loggers to emit redacted JSON.

    Uvicorn's ``--log-config logging.json`` is the primary runtime setup.
    This function is a safe fallback for tests or direct application imports
    and does not add duplicate handlers when JSON logging is already active.
    """
    root = logging.getLogger()
    root_has_json = any(
        isinstance(getattr(handler, "formatter", None), JsonFormatter)
        for handler in root.handlers
    )
    root.setLevel(level)
    if not root_has_json:
        root.addHandler(_build_handler())

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(logger_name)
        has_json = any(
            isinstance(getattr(handler, "formatter", None), JsonFormatter)
            for handler in uvicorn_logger.handlers
        )
        if not has_json:
            uvicorn_logger.handlers = [_build_handler()]
            uvicorn_logger.setLevel(logging.INFO)
            uvicorn_logger.propagate = False
