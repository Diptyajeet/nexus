from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime configuration. Every value can be set by an environment variable."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://nexus:nexus@127.0.0.1:5432/nexus"
    redis_url: str = "redis://127.0.0.1:6379/0"
    storage_dir: Path = Path("/data/uploads")

    # "fake" gives deterministic answers with no model, for CI and tests.
    provider: Literal["ollama", "fake"] = "ollama"
    ollama_base_url: str = "http://host.docker.internal:11434"
    chat_model: str = "qwen3:14b"
    fallback_chat_model: str = "qwen3:8b"
    embedding_model: str = "bge-m3"
    embedding_dim: int = 1024
    context_length: int = 8192
    max_output_tokens: int = 1200
    max_concurrent_generations: int = 1

    # Chosen from evals/results/results.md: reranking was slower and did not improve answers.
    search_mode: Literal["vector", "hybrid", "hybrid_rerank"] = "hybrid"
    rerank_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    model_cache_dir: Path = Path("/data/models")
    candidates: int = 30
    fused: int = 20
    keep: int = 8
    source_token_budget: int = 4500
    # Best cosine similarity below which a question counts as "not in the documents".
    # From evals/results: 0.40 blocks no answerable question, and the lowest scored 0.44.
    min_similarity: float = 0.40

    research_time_limit_s: int = 180
    research_max_rounds: int = 2

    session_days: int = 14
    cookie_secure: bool = False
    max_upload_mb: int = 50
    log_level: str = "INFO"

    login_limit_per_5min: int = 10
    upload_limit_per_hour: int = 100
    chat_limit_per_minute: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()
