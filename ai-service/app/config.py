"""Settings read from environment variables (prefix AI_) or a .env file."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AI_", env_file=".env", extra="ignore")

    mode: Literal["mock", "live"] = "mock"  # "live" (real LLM) arrives in Step 2
    internal_token: str = "change-me"  # shared secret the backend sends in X-Internal-Token
    log_level: str = "INFO"
    sentry_dsn: str = ""  # empty = Sentry off (local development)
    environment: str = "dev"  # shown in Sentry: dev, staging, prod

    # Defaults work when the app runs on your machine and the containers run in Docker.
    # docker-compose.yml overrides them with the container names.
    ollama_url: str = "http://localhost:11434"
    qdrant_url: str = "http://localhost:6333"
    database_url: str = "postgresql://tempo:tempo@localhost:5433/tempo"

    chat_model: str = "qwen3:8b"
    embed_model: str = "bge-m3"
    llm_timeout_seconds: float = 60
    llm_context_tokens: int = 8192  # Ollama's default (4096) is too small for the Planner prompt


@lru_cache
def get_settings() -> Settings:
    return Settings()
