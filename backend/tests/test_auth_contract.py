"""Compare the implementation with the separately approved wire contract."""

from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import create_application


def test_auth_contract(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "test")
    path = (
        Path(__file__).resolve().parents[2]
        / "adaptive_learning_claude_docs/auth.openapi.yaml"
    )
    contract = yaml.safe_load(path.read_text())
    app = create_application()
    schema = app.openapi()
    prefix = contract["servers"][0]["url"]

    def fields(doc, operation, code=None):
        data = (
            operation["responses"][code] if code else operation.get("requestBody", {})
        )
        if "content" not in data:
            return set(), set()
        obj = data["content"]["application/json"]["schema"]
        if "$ref" in obj:
            obj = doc["components"]["schemas"][obj["$ref"].split("/")[-1]]
        return set(obj["properties"]), set(obj["required"]) if code is None else set()

    seen = set()
    with TestClient(app) as c:
        for route, methods in contract["paths"].items():
            for method, expected in methods.items():
                url = prefix + route
                seen.add((method, url))
                actual = schema["paths"][url][method]
                code = next(k for k in expected["responses"] if k.startswith("2"))
                assert code in actual["responses"], route
                for status in (None, code):
                    assert fields(schema, actual, status) == fields(
                        contract, expected, status
                    ), route
                if method != "get":
                    result = c.request(method, url)
                    assert result.status_code == 403, route
                    assert result.headers["cache-control"] == "no-store"
                elif route.startswith("/users"):
                    assert c.get(url).status_code == 401
    assert len(seen) == 21
    assert seen == {
        (method, url)
        for url, methods in schema["paths"].items()
        if url.startswith(
            tuple(prefix + p for p in ("/auth/", "/admin/users", "/users/me"))
        )
        for method in methods
    }
