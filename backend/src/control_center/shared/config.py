"""Typed settings loaded from environment variables (and `.env` in local dev)."""

from enum import StrEnum
from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_PEPPER = "dev-only-pepper-change-me"


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    PROD = "prod"


class Settings(BaseSettings):
    """All config in one typed object. Missing or wrong values fail at startup, not mid-request."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "control-center"
    environment: Environment = Environment.LOCAL
    log_level: str = "INFO"

    # Browser origins allowed to call the API (the dashboard in local dev).
    cors_origins: list[str] = ["http://localhost:5173"]

    # Providers. Optional so the app still boots without keys; a provider without a key is disabled.
    gemini_api_key: SecretStr | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"

    # Data stores (used from Step 4 on).
    database_url: str = (
        "postgresql+asyncpg://control_center:control_center@localhost:5432/control_center"
    )
    valkey_url: str = "redis://localhost:6379/0"

    # Secret mixed into every API key hash. If the database leaks, keys can't be brute-forced
    # without it. Rotating it invalidates all keys.
    api_key_pepper: SecretStr = SecretStr(_DEV_PEPPER)

    @model_validator(mode="after")
    def _require_real_secrets_in_prod(self) -> "Settings":
        if (
            self.environment is Environment.PROD
            and self.api_key_pepper.get_secret_value() == _DEV_PEPPER
        ):
            raise ValueError("API_KEY_PEPPER must be set in production")
        return self


@lru_cache
def get_settings() -> Settings:
    """One cached instance per process. Tests override it via FastAPI dependency overrides."""
    return Settings()
