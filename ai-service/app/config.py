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

    chat_model: str = "qwen3.5:9b"
    embed_model: str = "bge-m3"
    embed_dimensions: int = 1024  # bge-m3 vectors have 1024 numbers
    qdrant_collection: str = "memories"
    llm_timeout_seconds: float = 60
    # Planner prompts are ~1,500 tokens (up to ~3,000 with 20 tasks) and answers ~400. 6144 keeps qwen3.5:9b
    # fully on an 8 GB GPU next to bge-m3; 8192 pushed 12% of it onto the CPU and made it slower.
    llm_context_tokens: int = 6144
    # A model that repeats itself would otherwise write until the context is full and hit the timeout.
    llm_max_output_tokens: int = 1536


@lru_cache
def get_settings() -> Settings:
    return Settings()
