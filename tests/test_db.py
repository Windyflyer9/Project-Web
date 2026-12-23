import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import db
from app.config import get_settings

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgresql://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgres://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("sqlite:///./dev.db", "sqlite:///./dev.db"),
    ],
)
def test_normalize_database_url(url: str, expected: str) -> None:
    assert db.normalize_database_url(url) == expected


def test_get_db_opens_and_closes_a_session_per_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[Session] = []
    closed: list[Session] = []
    real_factory = db.SessionLocal

    def tracking_factory() -> Session:
        session = real_factory()
        sessions.append(session)
        original_close = session.close

        def close() -> None:
            closed.append(session)
            original_close()

        session.close = close  # type: ignore[method-assign]
        return session

    monkeypatch.setattr(db, "SessionLocal", tracking_factory)

    app = FastAPI()

    @app.get("/ping-db")
    def ping_db(session: Session = Depends(db.get_db)) -> dict[str, int]:
        return {"value": session.execute(text("SELECT 1")).scalar_one()}

    client = TestClient(app)
    assert client.get("/ping-db").json() == {"value": 1}
    assert client.get("/ping-db").json() == {"value": 1}

    assert len(sessions) == 2
    assert sessions[0] is not sessions[1]
    assert closed == sessions


def test_alembic_upgrade_head_on_empty_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "empty.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    get_settings.cache_clear()
    try:
        config = Config(str(ROOT / "alembic.ini"))
        command.upgrade(config, "head")
    finally:
        get_settings.cache_clear()

    tables = sqlite3.connect(db_file).execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    ).fetchall()
    assert ("alembic_version",) in tables
