import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.auth import verify_password
from app.db import Base, create_db_engine, get_db
from app.main import app
from app.models import User

URL = "/api/auth/register"
PASSWORD = "correct horse battery"


def email_of_length(n: int) -> str:
    """A syntactically valid address of exactly n characters (64-char local part)."""
    local = "a" * 64
    tld = ".es"
    domain_body_len = n - len(local) - 1 - len(tld)
    labels = []
    while domain_body_len > 0:
        size = min(63, domain_body_len)
        labels.append("b" * size)
        domain_body_len -= size + 1  # +1 for the dot before the next label
    email = f"{local}@{'.'.join(labels)}{tld}"
    assert len(email) == n
    return email


@pytest.fixture
def db_session_factory(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def client(db_session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    def override_get_db() -> Iterator[Session]:
        with db_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_register_returns_201_with_public_user_data(client: TestClient) -> None:
    response = client.post(URL, json={"email": "  Ana@Example.COM ", "password": PASSWORD})

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "email", "created_at"}
    assert body["email"] == "ana@example.com"


def test_password_is_stored_only_as_argon2_hash(
    client: TestClient, db_session_factory: sessionmaker[Session]
) -> None:
    client.post(URL, json={"email": "ana@example.com", "password": PASSWORD})

    with db_session_factory() as db:
        user = db.scalars(select(User)).one()
    assert user.password_hash.startswith("$argon2id$")
    assert PASSWORD not in user.password_hash
    assert verify_password(user.password_hash, PASSWORD)
    assert not verify_password(user.password_hash, "wrong password")


def test_password_is_never_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        client.post(URL, json={"email": "ana@example.com", "password": PASSWORD})
        client.post(URL, json={"email": "ana@example.com", "password": PASSWORD})  # 409
        client.post(URL, json={"email": "bad", "password": PASSWORD})  # 422

    assert PASSWORD not in caplog.text


def test_existing_email_returns_409_whatever_the_case(client: TestClient) -> None:
    assert client.post(URL, json={"email": "ana@example.com", "password": PASSWORD}).status_code == 201

    response = client.post(URL, json={"email": "ANA@Example.com", "password": "another password"})

    assert response.status_code == 409


@pytest.mark.parametrize("length", [8, 128])
def test_password_length_limits_are_accepted(client: TestClient, length: int) -> None:
    response = client.post(URL, json={"email": "ana@example.com", "password": "p" * length})

    assert response.status_code == 201


def test_email_of_254_characters_is_accepted(client: TestClient) -> None:
    response = client.post(URL, json={"email": email_of_length(254), "password": PASSWORD})

    assert response.status_code == 201


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"email": "not-an-email", "password": PASSWORD}, id="invalid-email"),
        pytest.param({"email": email_of_length(255), "password": PASSWORD}, id="email-255-chars"),
        pytest.param({"email": "ana@example.com", "password": "p" * 7}, id="password-7-chars"),
        pytest.param({"email": "ana@example.com", "password": "p" * 129}, id="password-129-chars"),
        pytest.param({"email": "ana@example.com"}, id="missing-password"),
        pytest.param({"password": PASSWORD}, id="missing-email"),
    ],
)
def test_invalid_input_returns_422(client: TestClient, payload: dict[str, str]) -> None:
    response = client.post(URL, json=payload)

    assert response.status_code == 422


def test_422_response_does_not_echo_the_password(client: TestClient) -> None:
    response = client.post(URL, json={"email": "ana@example.com", "password": "short12"})

    assert response.status_code == 422
    assert "short12" not in response.text


def test_register_appears_in_openapi_docs(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()

    operation = schema["paths"][URL]["post"]
    assert {"201", "409", "422"} <= set(operation["responses"])
    assert client.get("/docs").status_code == 200


def test_created_at_is_returned_with_timezone(client: TestClient) -> None:
    response = client.post(URL, json={"email": "ana@example.com", "password": PASSWORD})

    created_at = response.json()["created_at"]
    assert created_at.endswith("Z") or created_at.endswith("+00:00")
