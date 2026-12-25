import os
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.db import create_db_engine
from app.models import User

ROOT = Path(__file__).resolve().parents[1]

# Set TEST_POSTGRES_URL (e.g. a throwaway Docker container) to also run these tests on PostgreSQL.
DATABASES = [
    pytest.param("sqlite", id="sqlite"),
    pytest.param(
        "postgres",
        id="postgres",
        marks=pytest.mark.skipif(
            not os.environ.get("TEST_POSTGRES_URL"), reason="TEST_POSTGRES_URL not set"
        ),
    ),
]


def run_alembic(url: str, monkeypatch: pytest.MonkeyPatch, revision: str, up: bool = True) -> None:
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    try:
        config = Config(str(ROOT / "alembic.ini"))
        (command.upgrade if up else command.downgrade)(config, revision)
    finally:
        get_settings.cache_clear()


@pytest.fixture(params=DATABASES)
def migrated_url(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[str]:
    if request.param == "sqlite":
        url = f"sqlite:///{tmp_path / 'test.db'}"
    else:
        url = os.environ["TEST_POSTGRES_URL"]
    run_alembic(url, monkeypatch, "head")
    yield url
    run_alembic(url, monkeypatch, "base", up=False)


@pytest.fixture
def session(migrated_url: str) -> Iterator[Session]:
    engine = create_db_engine(migrated_url)
    with sessionmaker(bind=engine)() as db:
        yield db
    engine.dispose()


def test_migration_creates_users_table(migrated_url: str) -> None:
    engine = create_db_engine(migrated_url)
    columns = {c["name"] for c in inspect(engine).get_columns("users")}
    engine.dispose()

    assert columns == {"id", "email", "password_hash", "created_at"}


def test_email_is_lowercased_and_created_at_set(session: Session) -> None:
    user = User(email="  Ana@Example.COM ", password_hash="hash")
    session.add(user)
    session.commit()

    assert user.id is not None
    assert user.email == "ana@example.com"
    assert isinstance(user.created_at, datetime)


def test_email_is_unique_regardless_of_case(session: Session) -> None:
    session.add(User(email="ana@example.com", password_hash="hash"))
    session.commit()

    session.add(User(email="ANA@example.com", password_hash="other"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_database_rejects_uppercase_email_written_directly(session: Session) -> None:
    with pytest.raises(IntegrityError):
        session.execute(
            text("INSERT INTO users (email, password_hash) VALUES ('Bob@X.com', 'hash')")
        )
        session.commit()


def test_downgrade_drops_users_table(migrated_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    run_alembic(migrated_url, monkeypatch, "base", up=False)
    engine = create_db_engine(migrated_url)
    tables = inspect(engine).get_table_names()
    engine.dispose()
    run_alembic(migrated_url, monkeypatch, "head")  # so the fixture teardown can downgrade again

    assert "users" not in tables
