"""Tests for `app.core.config.Settings`."""

from pathlib import Path

import pytest

from app.core.config import BACKEND_DIR, Settings, get_settings


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove any Settings-relevant env vars so defaults are observed."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name, raising=False)


def make_settings() -> Settings:
    # Ignore any local .env file so the test only sees defaults + monkeypatched env.
    return Settings(_env_file=None)  # type: ignore[call-arg]


@pytest.mark.usefixtures("clean_env")
def test_defaults_match_env_example() -> None:
    s = make_settings()
    assert s.APP_ENV == "development"
    assert s.SECRET_KEY.get_secret_value() == "change-me"
    assert s.ACCESS_TOKEN_EXPIRE_MINUTES == 30
    assert s.REFRESH_TOKEN_EXPIRE_DAYS == 7
    assert s.CORS_ORIGINS == ["http://localhost:5173"]
    assert s.DATABASE_URL == "postgresql+asyncpg://rag:rag@localhost:5432/rag"
    assert s.CHROMA_HOST == "localhost"
    assert s.CHROMA_PORT == 8001
    assert s.LLM_API_KEY.get_secret_value() == ""
    assert s.LLM_TEMPERATURE == 0.0
    assert (s.LLM_TIMEOUT_SECONDS, s.LLM_MAX_RETRIES) == (60.0, 2)
    assert s.EMBEDDING_MODEL == "BAAI/bge-m3"
    assert s.ACTIVE_CHUNKING_METHOD == "hierarchical"
    assert (s.RETRIEVAL_TOP_K_DENSE, s.RETRIEVAL_TOP_K_SPARSE) == (20, 20)
    assert s.RETRIEVAL_FINAL_K == 5
    assert s.RRF_K == 60
    assert (BACKEND_DIR / "../artifacts").resolve() == s.ARTIFACTS_DIR
    assert s.EVAL_LLM_MODEL == "gpt-4o"


@pytest.mark.usefixtures("clean_env")
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("http://a.test", ["http://a.test"]),
        ("http://a.test, http://b.test ,", ["http://a.test", "http://b.test"]),
        ('["http://a.test","http://b.test"]', ["http://a.test", "http://b.test"]),
    ],
)
def test_cors_origins_parsing(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: list[str]
) -> None:
    monkeypatch.setenv("CORS_ORIGINS", raw)
    assert expected == make_settings().CORS_ORIGINS


@pytest.mark.usefixtures("clean_env")
def test_env_overrides_and_types(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHROMA_PORT", "8000")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.3")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "12.5")
    monkeypatch.setenv("LLM_MAX_RETRIES", "4")
    monkeypatch.setenv("ARTIFACTS_DIR", "/artifacts")
    monkeypatch.setenv("ACTIVE_CHUNKING_METHOD", "semantic")
    s = make_settings()
    assert s.CHROMA_PORT == 8000
    assert s.LLM_TEMPERATURE == 0.3
    assert (s.LLM_TIMEOUT_SECONDS, s.LLM_MAX_RETRIES) == (12.5, 4)
    assert Path("/artifacts") == s.ARTIFACTS_DIR
    assert s.ACTIVE_CHUNKING_METHOD == "semantic"


@pytest.mark.usefixtures("clean_env")
def test_invalid_chunking_method_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACTIVE_CHUNKING_METHOD", "fixed")
    with pytest.raises(ValueError):
        make_settings()


def test_secrets_are_masked() -> None:
    assert "change-me" not in repr(make_settings())


def test_get_settings_is_cached() -> None:
    assert get_settings() is get_settings()
