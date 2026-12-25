import logging
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from itsdangerous import TimestampSigner

from app import auth as auth_module
from app.config import Settings, get_settings
from app.db import get_db
from app.main import SESSION_COOKIE, create_app

REGISTER = "/api/auth/register"
LOGIN = "/api/auth/login"
LOGOUT = "/api/auth/logout"
EMAIL = "ana@example.com"
PASSWORD = "correct horse battery"


@pytest.fixture
def registered(client: TestClient) -> dict:
    response = client.post(REGISTER, json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 201
    client.cookies.clear()
    return response.json()


def set_cookie_header(response) -> str:
    headers = [v for k, v in response.headers.multi_items() if k.lower() == "set-cookie"]
    assert len(headers) == 1, headers
    return headers[0]


def test_login_returns_200_and_sets_signed_session_cookie(
    client: TestClient, registered: dict
) -> None:
    response = client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD})

    assert response.status_code == 200
    assert response.json() == registered
    cookie = set_cookie_header(response)
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    flags = cookie.lower()
    assert "httponly" in flags
    assert "samesite=lax" in flags
    assert "secure" not in flags  # development: plain http://localhost must work
    # Signed with SESSION_SECRET: the signature verifies with it.
    value = cookie.split(";")[0].split("=", 1)[1]
    TimestampSigner(get_settings().session_secret).unsign(value)


def test_login_email_is_case_insensitive(client: TestClient, registered: dict) -> None:
    response = client.post(LOGIN, json={"email": "  ANA@Example.com ", "password": PASSWORD})

    assert response.status_code == 200


def test_session_cookie_is_secure_in_production(app: FastAPI, registered: dict) -> None:
    prod = create_app(Settings(_env_file=None, database_url="sqlite://", session_secret="s", env="production"))
    prod.dependency_overrides[get_db] = app.dependency_overrides[get_db]
    client = TestClient(prod, base_url="https://testserver")

    response = client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD})

    assert response.status_code == 200
    flags = set_cookie_header(response).lower()
    assert "secure" in flags and "httponly" in flags and "samesite=lax" in flags


@pytest.mark.parametrize(
    ("email", "password"),
    [
        pytest.param(EMAIL, "wrong password", id="wrong-password"),
        pytest.param("nobody@example.com", PASSWORD, id="unknown-email"),
        pytest.param("not-an-email", "x", id="malformed-email"),
        pytest.param(EMAIL, "", id="empty-password"),
    ],
)
def test_wrong_credentials_return_401_with_same_generic_message(
    client: TestClient, registered: dict, email: str, password: str
) -> None:
    response = client.post(LOGIN, json={"email": email, "password": password})

    assert response.status_code == 401
    assert response.json() == {
        "error": {"code": "wrong_credentials", "message": "Wrong email or password."}
    }
    assert "set-cookie" not in response.headers


def test_unknown_email_still_runs_a_password_check(
    client: TestClient, registered: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    real = auth_module.verify_password
    monkeypatch.setattr(auth_module, "verify_password", lambda h, p: calls.append(p) or real(h, p))

    client.post(LOGIN, json={"email": "nobody@example.com", "password": PASSWORD})

    assert calls == [PASSWORD]


def test_password_is_never_logged_on_login(
    client: TestClient, registered: dict, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD})
        client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD + "x"})

    assert PASSWORD not in caplog.text


def test_tampered_cookie_is_ignored(client: TestClient, registered: dict) -> None:
    client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD})
    value = client.cookies[SESSION_COOKIE]
    payload, timestamp, signature = value.rsplit(".", 2)
    forged = f"{payload}.{timestamp}.{'A' * len(signature)}"
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, forged)

    response = client.post(LOGOUT)

    # A bad signature means "no session": nothing to clear, so no Set-Cookie.
    assert response.status_code == 204
    assert "set-cookie" not in response.headers


def test_logout_clears_the_session_and_returns_204(client: TestClient, registered: dict) -> None:
    client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD})
    assert SESSION_COOKIE in client.cookies

    response = client.post(LOGOUT)

    assert response.status_code == 204
    assert response.content == b""
    cookie = set_cookie_header(response).lower()
    assert cookie.startswith(f"{SESSION_COOKIE}=null")
    assert "expires=thu, 01 jan 1970" in cookie
    assert SESSION_COOKIE not in client.cookies


def test_logout_without_session_is_also_204(client: TestClient) -> None:
    response = client.post(LOGOUT)

    assert response.status_code == 204


def test_login_and_logout_appear_in_openapi_docs(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    assert "401" in paths[LOGIN]["post"]["responses"]
    assert "204" in paths[LOGOUT]["post"]["responses"]
