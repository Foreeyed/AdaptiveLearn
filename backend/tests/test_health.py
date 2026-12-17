from fastapi.testclient import TestClient

from app.api.v1.endpoints import health as health_module
from app.core.config import settings
from app.main import app, create_application

client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "Adaptive Learning API"
    assert payload["version"] == "0.1.0"
    assert payload["environment"] in {"development", "test", "production"}


def test_health_does_not_depend_on_database(
    monkeypatch,
) -> None:
    def fail() -> bool:
        raise AssertionError("health must not check the database")

    monkeypatch.setattr(health_module, "check_database_connection", fail)

    assert client.get("/api/v1/health").status_code == 200


def test_ready_returns_ok_when_database_is_available(monkeypatch) -> None:
    monkeypatch.setattr(health_module, "check_database_connection", lambda: True)

    response = client.get("/api/v1/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}


def test_ready_returns_503_when_database_is_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(health_module, "check_database_connection", lambda: False)

    response = client.get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "SERVICE_UNAVAILABLE",
            "message": "База данных недоступна",
            "details": [],
        }
    }


def test_development_exposes_api_docs(monkeypatch) -> None:
    monkeypatch.setattr(settings, "app_env", "development")
    docs_client = TestClient(create_application())
    assert docs_client.get("/api/v1/docs").status_code == 200
    response = docs_client.get("/api/v1/openapi.json")

    assert response.status_code == 200
    assert {"/api/v1/health", "/api/v1/ready"} <= response.json()["paths"].keys()


def test_unknown_route_uses_error_contract() -> None:
    response = client.get("/api/v1/unknown")

    assert response.status_code == 404
    payload = response.json()
    assert payload["error"]["code"] == "NOT_FOUND"
    assert isinstance(payload["error"]["message"], str)
    assert payload["error"]["details"] == []
