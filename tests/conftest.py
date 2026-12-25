import os
from collections.abc import Iterator
from pathlib import Path

import pytest

# Test values, set before the app is imported so get_settings() succeeds.
os.environ.setdefault("DATABASE_URL", "sqlite://")  # in-memory
os.environ.setdefault("SESSION_SECRET", "test-secret")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.db import Base, create_db_engine, get_db  # noqa: E402
from app.main import app as default_app  # noqa: E402


@pytest.fixture
def db_session_factory(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    """A fresh SQLite file with all tables, one per test."""
    engine = create_db_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def app(db_session_factory: sessionmaker[Session]) -> Iterator[FastAPI]:
    def override_get_db() -> Iterator[Session]:
        with db_session_factory() as db:
            yield db

    default_app.dependency_overrides[get_db] = override_get_db
    yield default_app
    default_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)
