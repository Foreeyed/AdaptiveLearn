"""Shared password policy for CLI and HTTP services."""

from functools import cache
from hashlib import sha256
from pathlib import Path

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher(type=Type.ID, memory_cost=65536, time_cost=3, parallelism=4)


class PasswordPolicyError(ValueError):
    pass


@cache
def _common_passwords() -> frozenset[str]:
    path = Path(__file__).with_name("data") / "common-passwords.sha256"
    return frozenset(path.read_text(encoding="ascii").splitlines())


def validate_new_password(password: str) -> None:
    if not 15 <= len(password) <= 128:
        raise PasswordPolicyError("Пароль должен содержать от 15 до 128 символов.")
    # Only the dictionary lookup ignores case and outer whitespace.
    candidate = password.strip().casefold()
    if not candidate or sha256(candidate.encode()).hexdigest() in _common_passwords():
        raise PasswordPolicyError("Выберите менее распространённый пароль.")


def hash_password(password: str) -> str:
    validate_new_password(password)
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash or not password_hash.startswith("$argon2id$"):
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (InvalidHashError, VerificationError):
        return False
