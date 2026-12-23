"""Application settings, loaded from the environment and backend/.env."""

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_ignore_empty=True, extra="ignore"
    )

    database_url: str = "postgresql+asyncpg://news:news@127.0.0.1:5433/news"
    cors_origins: str = "http://localhost:3000"

    environment: Literal["development", "production"] = "development"
    # Every endpoint except /health needs this as a bearer token. Optional in development.
    api_token: SecretStr | None = None
    news_time_zone: str = "Asia/Kathmandu"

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

    # Embeddings. Vectors of different models cannot be compared, so there is no fallback:
    # after changing the provider or model, run python -m app.pipeline.reembed
    embedding_provider: Literal["nvidia", "gemini", "local"] = "nvidia"
    nvidia_embedding_model: str = "nvidia/nemotron-3.5-embed-1b"
    gemini_embedding_model: str = "gemini-embedding-2"
    local_embedding_model: str = "BAAI/bge-base-en-v1.5"
    embedding_requests_per_minute: int = Field(default=30, gt=0)
    # Gemini counts every text of a batch; its free tier allows 100 a minute and 1,000 a day.
    gemini_embedding_texts_per_minute: int = Field(default=90, gt=0)
    embedding_batch_size: int = Field(default=32, gt=0)

    # Stories. Similarity scales differ per model; tune with evals.run_cluster_eval.
    story_similarity: dict[str, float] = Field(
        default_factory=lambda: {"nvidia": 0.8, "gemini": 0.89, "local": 0.8}
    )
    story_window_hours: int = 48
    top_stories_hours: int = 48
    # Timelines: stories of one saga on different days are less alike than reports of
    # one event, so the bar is lower. Tune with evals.run_thread_eval (local and gemini:
    # measured; nvidia: scaled from its story threshold until measured).
    thread_similarity: dict[str, float] = Field(
        default_factory=lambda: {"nvidia": 0.6, "gemini": 0.8, "local": 0.6}
    )
    thread_window_days: int = Field(default=14, gt=0)
    # Closer than this, a similar story is another report of the same event (one the
    # clustering missed), not its next chapter.
    thread_min_gap_hours: int = Field(default=12, ge=0)

    # Telegram: alerts and the digest are skipped without both values.
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None
    alert_min_importance: int = Field(default=3, ge=1, le=5)
    # How close a story must be to a watched topic before the LLM looks at it.
    topic_similarity: dict[str, float] = Field(
        default_factory=lambda: {"nvidia": 0.45, "gemini": 0.67, "local": 0.6}
    )

    # Chat
    reranker: Literal["local", "none"] = "local"

    # MCP server: the API it reads from. Sends api_token when that is set.
    mcp_api_url: str = "http://127.0.0.1:8000"

    # Retention, in days
    chunk_days: int = Field(default=60, gt=7)
    raw_text_days: int = Field(default=30, gt=7)
    vector_days: int = Field(default=60, gt=7)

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

    @model_validator(mode="after")
    def _require_token_in_production(self) -> Self:
        if self.environment == "production" and self.api_token is None:
            raise ValueError("API_TOKEN is required when ENVIRONMENT=production")
        return self

    @property
    def topic_threshold(self) -> float:
        return self.topic_similarity.get(self.embedding_provider, 0.6)

    @property
    def story_threshold(self) -> float:
        return self.story_similarity.get(self.embedding_provider, 0.8)

    @property
    def thread_threshold(self) -> float:
        return self.thread_similarity.get(self.embedding_provider, 0.6)

    @property
    def provider_order(self) -> list[str]:
        return [p.strip().lower() for p in self.llm_providers.split(",") if p.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
