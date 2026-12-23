import logging
from collections.abc import Iterator

import pytest
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.errors import AppError

PASSWORD = "short12"


class TeapotError(AppError):
    status_code = 418
    code = "teapot"
    message = "I am a teapot."


@pytest.fixture
def test_routes(app: FastAPI) -> Iterator[None]:
    """Temporary routes that raise each kind of error."""
    router = APIRouter(prefix="/api/_test")

    @router.get("/app-error")
    def app_error() -> None:
        raise TeapotError

    @router.get("/app-error-custom-message")
    def app_error_custom() -> None:
        raise TeapotError("Short and stout.")

    @router.get("/http-exception")
    def http_exception() -> None:
        raise HTTPException(status_code=403, detail="No entry")

    @router.get("/crash")
    def crash() -> None:
        raise RuntimeError("secret internals")

    before = list(app.router.routes)
    app.include_router(router)
    yield
    app.router.routes[:] = before
    app.openapi_schema = None


def assert_error_shape(body: dict, code: str) -> str:
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]
    return body["error"]["message"]


def test_app_error_subclass(client: TestClient, test_routes: None) -> None:
    response = client.get("/api/_test/app-error")

    assert response.status_code == 418
    assert response.json() == {"error": {"code": "teapot", "message": "I am a teapot."}}


def test_app_error_with_custom_message(client: TestClient, test_routes: None) -> None:
    response = client.get("/api/_test/app-error-custom-message")

    assert response.json() == {"error": {"code": "teapot", "message": "Short and stout."}}


def test_http_exception(client: TestClient, test_routes: None) -> None:
    response = client.get("/api/_test/http-exception")

    assert response.status_code == 403
    assert response.json() == {"error": {"code": "forbidden", "message": "No entry."}}


def test_unknown_route_returns_404_in_the_same_format(client: TestClient) -> None:
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found."}}


def test_wrong_method_returns_405_in_the_same_format(client: TestClient) -> None:
    response = client.get("/api/auth/login")

    assert response.status_code == 405
    assert_error_shape(response.json(), "method_not_allowed")
    assert response.headers["allow"] == "POST"


def test_unhandled_exception_returns_500_without_internals(
    app: FastAPI, test_routes: None, caplog: pytest.LogCaptureFixture
) -> None:
    client = TestClient(app, raise_server_exceptions=False)

    with caplog.at_level(logging.ERROR):
        response = client.get("/api/_test/crash")

    assert response.status_code == 500
    assert_error_shape(response.json(), "internal_error")
    assert "secret internals" not in response.text
    assert "secret internals" in caplog.text  # still logged for us


@pytest.mark.parametrize(
    ("payload", "expected_message"),
    [
        ({"email": "ana@example.com", "password": PASSWORD}, "password: String should have at least 8 characters."),
        ({"password": "long enough password"}, "email is required."),
        ({}, "email is required. password is required."),
        (
            {"email": "nope", "password": "long enough password"},
            "email: value is not a valid email address: An email address must have an @-sign.",
        ),
    ],
)
def test_validation_error_names_the_field(
    client: TestClient, payload: dict, expected_message: str
) -> None:
    response = client.post("/api/auth/register", json=payload)

    assert response.status_code == 422
    assert assert_error_shape(response.json(), "validation_error") == expected_message
    assert PASSWORD not in response.text


def test_invalid_json_body(client: TestClient) -> None:
    response = client.post(
        "/api/auth/register", content=b"{not json", headers={"content-type": "application/json"}
    )

    assert response.status_code == 422
    assert response.json() == {
        "error": {"code": "validation_error", "message": "The request body is not valid JSON."}
    }


def test_missing_body(client: TestClient) -> None:
    response = client.post("/api/auth/register")

    assert response.status_code == 422
    assert response.json()["error"]["message"] == "The request body is required."


def test_openapi_documents_the_error_schema(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    ref = "#/components/schemas/ErrorResponse"

    for path, method, code in [
        ("/api/auth/register", "post", "409"),
        ("/api/auth/register", "post", "422"),
        ("/api/auth/login", "post", "401"),
        ("/api/auth/login", "post", "422"),
        ("/api/auth/me", "get", "401"),
    ]:
        response = schema["paths"][path][method]["responses"][code]
        assert response["content"]["application/json"]["schema"]["$ref"] == ref, (path, code)
    assert "HTTPValidationError" not in schema["components"]["schemas"]
