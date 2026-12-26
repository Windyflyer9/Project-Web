"""Regression tests for the problems found in the smoke test on the public URL (#15)."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

PAGES = ["/", "/login", "/register"]


# Issue #28: HEAD returned 405.
@pytest.mark.parametrize("path", ["/api/health", *PAGES, "/favicon.ico"])
def test_head_is_allowed_and_matches_get(client: TestClient, path: str) -> None:
    get = client.get(path)
    head = client.head(path)

    assert head.status_code == 200
    assert head.content == b""
    assert head.headers["content-type"] == get.headers["content-type"]


def test_head_health_is_not_duplicated_in_the_api_docs(client: TestClient) -> None:
    operations = client.get("/openapi.json").json()["paths"]["/api/health"]

    assert set(operations) == {"get"}


# Issue #29: no security headers.
@pytest.mark.parametrize("path", ["/api/health", "/login", "/api/auth/me", "/static/js/api.js"])
def test_security_headers_on_every_response(client: TestClient, path: str) -> None:
    headers = client.get(path).headers

    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert headers["x-frame-options"] == "DENY"
    csp = headers["content-security-policy"]
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp


def test_docs_keep_working_with_only_anti_framing_policy(client: TestClient) -> None:
    response = client.get("/docs")

    assert response.status_code == 200
    assert response.headers["content-security-policy"] == "frame-ancestors 'none'"
    assert response.headers["x-frame-options"] == "DENY"


def test_no_hsts_in_development(client: TestClient) -> None:
    assert "strict-transport-security" not in client.get("/api/health").headers


def test_hsts_in_production() -> None:
    prod = create_app(
        Settings(_env_file=None, database_url="sqlite://", session_secret="s", env="production")
    )
    headers = TestClient(prod, base_url="https://testserver").get("/api/health").headers

    assert headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"


def test_error_responses_also_get_security_headers(client: TestClient) -> None:
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.headers["x-frame-options"] == "DENY"


# Issue #30: /favicon.ico was a 404.
def test_favicon_is_served(client: TestClient) -> None:
    response = client.get("/favicon.ico")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    assert response.content.startswith(b"<svg")


@pytest.mark.parametrize("path", PAGES)
def test_pages_link_the_favicon(client: TestClient, path: str) -> None:
    html = client.get(path).text

    assert '<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">' in html
    assert client.get("/static/favicon.svg").status_code == 200
