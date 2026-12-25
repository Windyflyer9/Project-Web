import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.auth import CurrentUser
from app.main import SESSION_COOKIE
from app.models import User

REGISTER = "/api/auth/register"
LOGIN = "/api/auth/login"
LOGOUT = "/api/auth/logout"
ME = "/api/auth/me"
EMAIL = "ana@example.com"
PASSWORD = "correct horse battery"
NOT_LOGGED_IN = {"error": {"code": "not_logged_in", "message": "Not logged in."}}


@pytest.fixture
def logged_in(client: TestClient) -> dict:
    user = client.post(REGISTER, json={"email": EMAIL, "password": PASSWORD}).json()
    assert client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD}).status_code == 200
    return user


def test_me_returns_the_logged_in_user(client: TestClient, logged_in: dict) -> None:
    response = client.get(ME)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == logged_in["id"]
    assert body["email"] == EMAIL
    assert "password_hash" not in body


def test_me_without_session_returns_401(client: TestClient) -> None:
    response = client.get(ME)

    assert response.status_code == 401
    assert response.json() == NOT_LOGGED_IN


def test_me_after_logout_returns_401(client: TestClient, logged_in: dict) -> None:
    client.post(LOGOUT)

    assert client.get(ME).status_code == 401


def test_me_with_forged_cookie_returns_401(client: TestClient, logged_in: dict) -> None:
    payload, timestamp, signature = client.cookies[SESSION_COOKIE].rsplit(".", 2)
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, f"{payload}.{timestamp}.{'A' * len(signature)}")

    assert client.get(ME).status_code == 401


def test_me_for_deleted_account_returns_401_and_clears_cookie(
    client: TestClient, logged_in: dict, db_session_factory: sessionmaker[Session]
) -> None:
    with db_session_factory() as db:
        db.delete(db.get(User, logged_in["id"]))
        db.commit()

    response = client.get(ME)

    assert response.status_code == 401
    assert response.headers["set-cookie"].startswith(f"{SESSION_COOKIE}=null")


def test_any_route_can_require_a_logged_in_user(app: FastAPI, logged_in: dict) -> None:
    @app.get("/api/_test/protected")
    def protected(user: CurrentUser) -> dict[str, str]:
        return {"hello": user.email}

    try:
        anonymous = TestClient(app)
        assert anonymous.get("/api/_test/protected").status_code == 401

        client = TestClient(app)
        client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD})
        assert client.get("/api/_test/protected").json() == {"hello": EMAIL}
    finally:
        app.router.routes[:] = [
            r for r in app.router.routes if getattr(r, "path", None) != "/api/_test/protected"
        ]
        app.openapi_schema = None


def test_me_appears_in_openapi_docs(client: TestClient) -> None:
    operation = client.get("/openapi.json").json()["paths"][ME]["get"]

    assert {"200", "401"} <= set(operation["responses"])
