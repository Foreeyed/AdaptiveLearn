"""CSRF groundwork for the future cookie-based authentication flow.

The refresh token will live in an HttpOnly cookie (see DECISIONS.md), so unsafe
requests must also carry a CSRF token. This module implements the double-submit
cookie pattern without enforcing it on any route yet: authentication endpoints
will opt in with ``Depends(verify_csrf)`` in a later stage.
"""

import secrets

from fastapi import HTTPException, Request, Response, status

from app.core.config import settings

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
