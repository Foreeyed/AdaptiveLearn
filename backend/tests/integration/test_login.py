from secrets import token_urlsafe


def test_limits(browser):
    c, _ = browser
    data = {"email": "missing@example.com", "password": token_urlsafe()}
    for _ in range(5):
        assert c.post("auth/login", json=data).status_code == 401
    result = c.post("auth/login", json=data)
    assert result.status_code == 429 and 0 < int(result.headers["retry-after"]) <= 900


def test_refresh(browser, signed_in):
    c, _ = browser
    assert c.post("auth/refresh", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    original = c.cookies["refresh_token"]
    assert c.post("auth/refresh").status_code == 200
    assert original != c.cookies["refresh_token"]
    c.cookies.set(
        "refresh_token", original, domain="localhost.local", path="/api/v1/auth"
    )
    conflict = c.post("auth/refresh")
    assert conflict.status_code == 409 and "set-cookie" not in conflict.headers
    assert c.post("auth/logout-all").status_code == 204
    assert "refresh_token" not in c.cookies
    c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
    assert c.post("auth/refresh").status_code == 401
    assert c.post("auth/logout").status_code == 204
