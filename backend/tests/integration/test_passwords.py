from secrets import token_urlsafe

import pytest


@pytest.mark.parametrize("correct", [True, False])
def test_fifth_check(browser, signed_in, correct):
    c, mail = browser
    email = {"email": signed_in["email"]}
    for _ in range(2):
        assert c.post("auth/password/forgot", json=email).status_code == 202
    assert len(mail) == 1
    code = mail[0][2]
    assert len(code) == 6
    wrong = email | {"code": f"{(int(code) + 1) % 1000000:06d}"}
    for _ in range(4):
        assert c.post("auth/password/verify", json=wrong).status_code == 400
    result = c.post(
        "auth/password/verify", json=email | {"code": code} if correct else wrong
    )
    if not correct:
        assert result.status_code == 400
        assert (
            c.post("auth/password/verify", json=email | {"code": code}).status_code
            == 429
        )
        return
    assert result.status_code == 200
    assert (
        c.post("auth/password/verify", json=email | {"code": code}).status_code == 400
    )
    body = {
        "reset_token": result.json()["reset_token"],
        "new_password": token_urlsafe(),
    }
    assert (
        c.post("auth/password/reset", json=body | {"new_password": "short"}).status_code
        == 422
    )
    for status in (204, 400):
        assert c.post("auth/password/reset", json=body).status_code == status
    assert c.post("auth/refresh").status_code == 401
    assert (
        c.post(
            "auth/login", json=email | {"password": body["new_password"]}
        ).status_code
        == 200
    )


def test_change(browser, signed_in):
    c, _ = browser
    body = {"current_password": signed_in["password"], "new_password": token_urlsafe()}
    assert (
        c.patch(
            "users/me/password", json=body | {"current_password": "bad"}
        ).status_code
        == 400
    )
    assert c.patch("users/me/password", json=body).status_code == 204
    assert c.post("auth/refresh").status_code == 401
