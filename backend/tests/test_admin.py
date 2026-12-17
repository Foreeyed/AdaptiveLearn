import sys
import warnings
from getpass import GetPassWarning
from secrets import token_urlsafe
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app import cli
from app.core.security import (
    PasswordPolicyError,
    hash_password,
    validate_new_password,
    verify_password,
)
from app.services.admin import BootstrapError, create_first_admin, normalize_email


@pytest.mark.parametrize("size", [15, 128])
def test_password_boundaries(size):
    validate_new_password("ю" * size)


@pytest.mark.parametrize(
    "value", ["я" * 14, "🙂" * 129, " " * 15, "    PaSsWoRd    ", "123456789012345"]
)
def test_password_policy(value):
    with pytest.raises(PasswordPolicyError) as error:
        hash_password(value)
    assert value not in str(error.value)


def test_argon2id_preserves_spaces_and_unicode():
    value = f" Ж🙂{token_urlsafe()} "
    encoded = hash_password(value)
    assert encoded.startswith("$argon2id$")
    assert encoded != hash_password(value)
    assert verify_password(value, encoded)
    assert not verify_password(value.strip(), encoded)
    for invalid in [None, "", "$argon2id$invalid", "invalid"]:
        assert not verify_password(value, invalid)


def test_email_normalization():
    assert normalize_email("  A.B+Tag@Example.COM ") == "a.b+tag@example.com"
    with pytest.raises(BootstrapError):
        normalize_email("not-an-address")


@pytest.mark.parametrize(
    "override",
    [{"email_confirmed": False}, {"first_name": " "}, {"last_name": "x" * 101}],
)
def test_bad_admin_input_never_opens_session(override):
    sessions = Mock()
    args = {
        "email": "admin@example.com",
        "first_name": "Анна",
        "last_name": "Орлова",
        "password": token_urlsafe(),
        "email_confirmed": True,
    }
    with pytest.raises(BootstrapError):
        create_first_admin(sessions, **(args | override))
    sessions.begin.assert_not_called()


@pytest.mark.parametrize(
    "case", ["success", "cancel", "mismatch", "echo", "eof", "database", "argv"]
)
def test_cli(monkeypatch, capsys, case):
    secret = token_urlsafe()
    monkeypatch.setattr(
        sys, "argv", ["cli", "create-admin"] + ([secret] if case == "argv" else [])
    )
    inputs = [
        " User@Example.com ",
        "Анна",
        "Орлова",
        "нет" if case == "cancel" else "да",
    ]
    monkeypatch.setattr("builtins.input", Mock(side_effect=inputs))

    def echo(prompt):
        warnings.warn("echo", GetPassWarning)

    getpass = Mock(side_effect=[secret, "other" if case == "mismatch" else secret])
    if case == "echo":
        getpass.side_effect = echo
    if case == "eof":
        getpass.side_effect = EOFError
    monkeypatch.setattr(cli, "getpass", getpass)
    factory = Mock()
    monkeypatch.setattr(cli, "get_session_factory", factory)
    create = Mock()
    if case == "database":
        create.side_effect = SQLAlchemyError(secret)
    monkeypatch.setattr(cli, "create_first_admin", create)
    assert cli.main() == (0 if case == "success" else 2 if case == "argv" else 1)
    if case in {"success", "database"}:
        create.assert_called_once_with(
            factory.return_value,
            email="user@example.com",
            first_name="Анна",
            last_name="Орлова",
            password=secret,
            email_confirmed=True,
        )
    else:
        factory.assert_not_called()
        create.assert_not_called()
    if case in {"cancel", "argv"}:
        getpass.assert_not_called()
    out, err = capsys.readouterr()
    assert secret not in out + err
