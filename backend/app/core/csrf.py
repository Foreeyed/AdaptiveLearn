"""Double submit and signed CSRF tokens for browser requests."""

import hmac
import secrets

from fastapi import HTTPException, Request, Response, status

from app.core.config import settings
from app.services.sessions import key

CSRF_HEADER_NAME = "X-CSRF-Token"
CSRF_COOKIE_NAME = "csrf_token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


def generate_csrf_token() -> str:
    """Return a cryptographically strong, URL-safe CSRF token."""
    return secrets.token_urlsafe(32)


def set_csrf_cookie(response: Response, token: str | None = None) -> str:
    """Set the readable CSRF cookie and return the token.

    The cookie is intentionally not HttpOnly: the frontend must read it and
    send the value back in the ``X-CSRF-Token`` header. It is Secure in
    production and SameSite=Strict, matching the planned refresh-cookie policy.
    """
    csrf_token = token or generate_csrf_token()
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.app_env == "production",
        samesite="strict",
        path="/",
    )
    return csrf_token


async def verify_csrf(request: Request) -> None:
    """Reject unsafe requests without a matching CSRF cookie and header.

    This dependency is ready for future state-changing auth routes. Safe
    methods are always allowed so normal navigation and reads keep working.
    """
    if request.method.upper() in SAFE_METHODS:
        return

    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get(CSRF_HEADER_NAME)

    if (
        not cookie_token
        or not header_token
        or not secrets.compare_digest(
            cookie_token.encode("utf-8"),
            header_token.encode("utf-8"),
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF-токен отсутствует или недействителен",
        )


def signed_token(family="public"):
    nonce = generate_csrf_token()
    signature = hmac.digest(key("csrf"), f"{family}:{nonce}".encode(), "sha256").hex()
    return f"{family}.{nonce}.{signature}"


def valid_signature(value: str, family=None):
    parts = value.split(".")
    if len(parts) != 3 or not value.isascii():
        return False
    scope, nonce, sig = parts
    expected = hmac.digest(key("csrf"), f"{scope}:{nonce}".encode(), "sha256").hex()
    return (family is None or str(family) == scope) and secrets.compare_digest(
        sig, expected
    )


def require_family(request: Request, family):
    if not valid_signature(request.cookies.get(CSRF_COOKIE_NAME, ""), family):
        raise HTTPException(403)


async def browser_guard(request: Request):
    if request.method in SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if (
        not origin
        or origin not in settings.cors_origins
        or (settings.app_env == "production" and not origin.startswith("https://"))
    ):
        raise HTTPException(403)
    await verify_csrf(request)
    require_family(request, None)
