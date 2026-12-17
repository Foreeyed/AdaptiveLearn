from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import create_application


def test_production_disables_swagger_and_openapi(monkeypatch) -> None:
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "app_debug", False)

    application = create_application()
    client = TestClient(application)

    assert application.docs_url is None
    assert application.openapi_url is None
    assert "docs" not in client.get("/").json()
    assert client.get("/api/v1/docs").status_code == 404
    assert client.get("/api/v1/openapi.json").status_code == 404


def test_cors_uses_explicit_methods_and_headers(monkeypatch) -> None:
    monkeypatch.setattr(settings, "cors_origins", ["http://localhost:5173"])
    monkeypatch.setattr(settings, "cors_allow_methods", ["GET", "POST"])
    monkeypatch.setattr(
        settings,
        "cors_allow_headers",
        ["Accept", "Content-Type", "X-CSRF-Token"],
    )

    application = create_application()
    client = TestClient(application)

    preflight = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "X-CSRF-Token",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "POST" in preflight.headers["access-control-allow-methods"]
    assert "X-CSRF-Token" in preflight.headers["access-control-allow-headers"]

    disallowed = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert disallowed.status_code == 400
