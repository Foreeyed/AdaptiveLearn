from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.core.exceptions import register_exception_handlers


def _build_app() -> FastAPI:
    application = FastAPI()
    register_exception_handlers(application)

    @application.get("/default-not-found")
    def default_not_found() -> None:
        raise HTTPException(status_code=404)

    @application.get("/explicit-not-found")
    def explicit_not_found() -> None:
        raise HTTPException(status_code=404, detail="Курс не найден")

    @application.get("/unauthorized")
    def unauthorized() -> None:
        raise HTTPException(status_code=401)

    @application.get("/unavailable")
    def unavailable() -> None:
        raise HTTPException(status_code=503, detail="База данных недоступна")

    @application.get("/internal-with-secret")
    def internal_with_secret() -> None:
        raise HTTPException(
            status_code=500,
            detail="postgresql://user:secret@db/app",
        )

    @application.get("/boom")
    def boom() -> None:
        raise RuntimeError("password=secret")

    @application.get("/validate")
    def validate(page: int) -> dict[str, int]:
        return {"page": page}

    return application


def test_default_framework_detail_uses_russian_message() -> None:
    client = TestClient(_build_app())

    response = client.get("/default-not-found")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "NOT_FOUND",
            "message": "Ресурс не найден",
            "details": [],
        }
    }


def test_explicit_business_detail_is_preserved() -> None:
    client = TestClient(_build_app())

    response = client.get("/explicit-not-found")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Курс не найден"


def test_unauthorized_response_has_bearer_challenge() -> None:
    client = TestClient(_build_app())

    response = client.get("/unauthorized")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_service_unavailable_uses_error_contract() -> None:
    client = TestClient(_build_app())

    response = client.get("/unavailable")

    assert response.status_code == 503
    payload = response.json()
    assert payload["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert payload["error"]["message"] == "База данных недоступна"
    assert payload["error"]["details"] == []


def test_500_does_not_expose_exception_details() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)

    for path in ("/internal-with-secret", "/boom"):
        response = client.get(path)
        assert response.status_code == 500
        payload = response.json()
        assert payload["error"]["code"] == "INTERNAL_ERROR"
        assert payload["error"]["message"] == "Внутренняя ошибка сервера"
        assert "secret" not in response.text
        assert "postgresql://" not in response.text


def test_validation_error_uses_error_contract() -> None:
    client = TestClient(_build_app())

    response = client.get("/validate", params={"page": "not-a-number"})

    assert response.status_code == 422
    payload = response.json()
    assert payload["error"]["code"] == "VALIDATION_ERROR"
    assert payload["error"]["details"]
    assert payload["error"]["details"][0]["field"] == "query.page"
