import pytest

from app.config import MissingSettingsError, Settings, get_settings


@pytest.fixture(autouse=True)
def clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_reads_settings_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./x.db")
    monkeypatch.setenv("SESSION_SECRET", "s3cret")
    monkeypatch.setenv("ENV", "production")

    settings = Settings(_env_file=None)

    assert settings.database_url == "sqlite:///./x.db"
    assert settings.session_secret == "s3cret"
    assert settings.env == "production"


def test_env_defaults_to_development(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENV", "")

    assert Settings(_env_file=None).env == "development"


@pytest.mark.parametrize("missing", ["DATABASE_URL", "SESSION_SECRET"])
def test_missing_required_variable_gives_clear_error(
    monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.setenv(missing, "")
    monkeypatch.setitem(Settings.model_config, "env_file", None)

    with pytest.raises(MissingSettingsError, match=f"{missing} is required but not set"):
        get_settings()
