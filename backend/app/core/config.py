"""Application settings loaded from environment variables / `.env` files."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent

ChunkingMethod = Literal["recursive", "hierarchical", "semantic"]


class Settings(BaseSettings):
    """Typed view of every variable in `.env.example`.

    `.env` is read from the repo root and from `backend/` (the latter wins);
    real environment variables override both.
    """

    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    APP_ENV: Literal["development", "test", "production"] = "development"
    SECRET_KEY: SecretStr = SecretStr("change-me")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )
    ADMIN_EMAIL: str = "admin@pens.ac.id"
    ADMIN_PASSWORD: SecretStr = SecretStr("change-me")

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://rag:rag@localhost:5432/rag"
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8001

    # Models
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_API_KEY: SecretStr = SecretStr("")
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_TEMPERATURE: float = 0.0
    LLM_TIMEOUT_SECONDS: float = 60.0
    LLM_MAX_RETRIES: int = 2
    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    EMBEDDING_DEVICE: str = "cpu"
    MINERU_API_KEY: SecretStr = SecretStr("")
    MINERU_API_BASE_URL: str = "https://mineru.net/api/v4"
    MINERU_MODEL_VERSION: str = "vlm"
    MINERU_LANGUAGE: str = "auto"
    MINERU_VERIFY_DOWNLOAD_SSL: bool = True

    # Documents
    UPLOAD_DIR: Path = Path("../artifacts/uploads")
    MAX_UPLOAD_BYTES: int = 50 * 1024 * 1024

    # RAG
    ACTIVE_CHUNKING_METHOD: ChunkingMethod = "hierarchical"
    RETRIEVAL_TOP_K_DENSE: int = 20
    RETRIEVAL_TOP_K_SPARSE: int = 20
    RETRIEVAL_FINAL_K: int = 5
    RRF_K: int = 60
    ARTIFACTS_DIR: Path = Path("../artifacts")

    # Evaluation
    EVAL_LLM_MODEL: str = "gpt-4o"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        """Accept a comma-separated string (or a JSON list) and return a list of origins."""
        if isinstance(value, str):
            raw = value.strip()
            if raw.startswith("["):
                return json.loads(raw)
            return [origin.strip() for origin in raw.split(",") if origin.strip()]
        return value

    @field_validator("ARTIFACTS_DIR", mode="after")
    @classmethod
    def _resolve_artifacts_dir(cls, value: Path) -> Path:
        """Resolve relative paths against `backend/` so the result is independent of CWD."""
        return value if value.is_absolute() else (BACKEND_DIR / value).resolve()

    @field_validator("UPLOAD_DIR", mode="after")
    @classmethod
    def _resolve_upload_dir(cls, value: Path) -> Path:
        """Resolve relative paths against `backend/` so the result is independent of CWD."""
        return value if value.is_absolute() else (BACKEND_DIR / value).resolve()


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide cached settings instance."""
    return Settings()
