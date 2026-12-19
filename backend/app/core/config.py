"""Application settings, loaded from the environment and backend/.env."""

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_ignore_empty=True, extra="ignore"
    )

    database_url: str = "postgresql+asyncpg://news:news@127.0.0.1:5433/news"
    cors_origins: str = "http://localhost:3000"

    # LLM: tried in order, providers without a key are skipped.
    llm_providers: str = "nvidia,gemini,groq"
    nvidia_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    nvidia_model: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
    gemini_model: str = "gemini-3.1-flash-lite"
    groq_model: str = "openai/gpt-oss-20b"
    # Extra request fields for NVIDIA-hosted models, e.g. to switch off reasoning.
    nvidia_extra_body: dict[str, Any] = Field(
        default_factory=lambda: {"chat_template_kwargs": {"enable_thinking": False}}
    )
    nvidia_requests_per_minute: int = Field(default=30, gt=0)
    gemini_requests_per_minute: int = Field(default=10, gt=0)
    groq_requests_per_minute: int = Field(default=8, gt=0)
    llm_timeout_seconds: float = 90
    # model -> [input, output] USD per 1M tokens. Unlisted models are free tier, cost 0.
    llm_prices: dict[str, tuple[float, float]] = Field(default_factory=dict)

    # Fetching
    user_agent: str = "NewsAgent/0.1 (personal RSS reader)"
    fetch_timeout_seconds: float = 20
    fetch_min_interval_seconds: float = 1.0
    fetch_max_bytes: int = 5_000_000
    fetch_max_items_per_source: int = 30
    fetch_max_age_days: int = 7

    # Pipeline
    pipeline_max_articles: int = 100
    pipeline_concurrency: int = Field(default=4, gt=0)
    summary_max_attempts: int = 3
    resort_days: int = 7
    resort_batch_size: int = Field(default=10, gt=0)

    @property
    def provider_order(self) -> list[str]:
        return [p.strip().lower() for p in self.llm_providers.split(",") if p.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
