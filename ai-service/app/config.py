"""Settings read from environment variables (prefix AI_) or a .env file."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AI_", env_file=".env", extra="ignore")

    mode: Literal["mock", "live"] = "mock"
    internal_token: str = "change-me"  # shared secret the backend sends
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
