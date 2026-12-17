from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core import csrf
from app.core.csrf import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    generate_csrf_token,
    set_csrf_cookie,
    verify_csrf,
)
from app.core.exceptions import register_exception_handlers


def _build_app() -> FastAPI:
    application = FastAPI()
    register_exception_handlers(application)

    @application.get("/safe", dependencies=[Depends(verify_csrf)])
    def safe() -> dict[str, str]:
        return {"status": "ok"}

    @application.post("/unsafe", dependencies=[Depends(verify_csrf)])
    def unsafe() -> dict[str, str]:
        return {"status": "ok"}

    return application


def test_token_is_random_and_url_safe() -> None:
    first = generate_csrf_token()
    second = generate_csrf_token()

    assert first != second
    assert len(first) >= 32
    assert all(character.isalnum() or character in "-_" for character in first)


def test_safe_methods_do_not_require_token() -> None:
    client = TestClient(_build_app())

    assert client.get("/safe").status_code == 200


def test_unsafe_request_without_token_is_rejected() -> None:
    client = TestClient(_build_app())

    response = client.post("/unsafe")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_matching_cookie_and_header_are_accepted() -> None:
    client = TestClient(_build_app())
    token = generate_csrf_token()
    client.cookies.set(CSRF_COOKIE_NAME, token)

    response = client.post(
        "/unsafe",
        headers={CSRF_HEADER_NAME: token},
    )

    assert response.status_code == 200


def test_mismatched_tokens_are_rejected() -> None:
    client = TestClient(_build_app())
    client.cookies.set(CSRF_COOKIE_NAME, generate_csrf_token())

    response = client.post(
        "/unsafe",
        headers={CSRF_HEADER_NAME: generate_csrf_token()},
    )

    assert response.status_code == 403


def test_cookie_is_readable_by_frontend(monkeypatch) -> None:
    from starlette.responses import Response

    monkeypatch.setattr(csrf.settings, "app_env", "development")
    response = Response()
    token = set_csrf_cookie(response)

    cookie = response.headers["set-cookie"]
    assert f"{CSRF_COOKIE_NAME}={token}" in cookie
    assert "HttpOnly" not in cookie
    assert "SameSite=strict" in cookie
    assert "Secure" not in cookie


def test_cookie_is_secure_in_production(monkeypatch) -> None:
    from starlette.responses import Response

    monkeypatch.setattr(csrf.settings, "app_env", "production")
    response = Response()
    set_csrf_cookie(response)

    assert "Secure" in response.headers["set-cookie"]
