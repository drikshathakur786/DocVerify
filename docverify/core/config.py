"""Application configuration backed by Pydantic v2 BaseSettings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal["groq", "openai", "gemini", "mock"]


class Settings(BaseSettings):
    """Centralized settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    llm_provider: LLMProvider = Field(default="groq", alias="DOCVERIFY_LLM_PROVIDER")
    llm_model: str = Field(
        default="llama-3.3-70b-versatile",
        alias="DOCVERIFY_LLM_MODEL",
    )
    llm_temperature: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        alias="DOCVERIFY_LLM_TEMPERATURE",
    )
    llm_timeout_seconds: float = Field(
        default=45.0,
        gt=0.0,
        alias="DOCVERIFY_LLM_TIMEOUT_SECONDS",
    )
    llm_max_retries: int = Field(
        default=3,
        ge=0,
        le=10,
        alias="DOCVERIFY_LLM_MAX_RETRIES",
    )

    groq_api_key: SecretStr | None = Field(default=None, alias="GROQ_API_KEY")
    openai_api_key: SecretStr | None = Field(default=None, alias="OPENAI_API_KEY")
    gemini_api_key: SecretStr | None = Field(default=None, alias="GEMINI_API_KEY")

    env: str = Field(default="dev", alias="DOCVERIFY_ENV")
    log_level: str = Field(default="INFO", alias="DOCVERIFY_LOG_LEVEL")
    data_dir: Path = Field(default=Path("data"), alias="DOCVERIFY_DATA_DIR")
    database_url: str = Field(default="sqlite:///docverify.db", alias="DOCVERIFY_DATABASE_URL")
    qdrant_url: str | None = Field(default=None, alias="QDRANT_URL")
    qdrant_api_key: SecretStr | None = Field(default=None, alias="QDRANT_API_KEY")
    embedding_model: str = Field(
        default="BAAI/bge-small-en-v1.5", alias="DOCVERIFY_EMBEDDING_MODEL"
    )
    use_local_bge: bool = Field(default=False, alias="DOCVERIFY_USE_LOCAL_BGE")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
