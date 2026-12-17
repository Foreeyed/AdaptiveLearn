from fastapi.testclient import TestClient

from app.api.v1.endpoints import health as health_module
from app.main import app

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


def test_openapi_contains_health_endpoint() -> None:
    response = client.get("/api/v1/openapi.json")

    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]


def test_unknown_route_uses_error_contract() -> None:
    response = client.get("/api/v1/unknown")

    assert response.status_code == 404
    payload = response.json()
    assert payload["error"]["code"] == "NOT_FOUND"
    assert isinstance(payload["error"]["message"], str)
    assert payload["error"]["details"] == []
