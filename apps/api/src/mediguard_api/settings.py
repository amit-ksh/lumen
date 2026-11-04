"""Fail-closed configuration for the local bootstrap surface."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_env: Literal["development", "test", "demo", "production"] = "development"
    database_url: SecretStr | None = None
    session_secret: SecretStr | None = Field(default=None, min_length=32)
    sensor_token_pepper: SecretStr | None = Field(default=None, min_length=32)
    session_cookie_secure: bool = True
    ai_enabled: bool = False
    demo_mode: bool = False
    demo_seed: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @model_validator(mode="after")
    def validate_boundaries(self) -> "Settings":
        for secret in (self.database_url, self.session_secret, self.sensor_token_pepper):
            if secret and any(
                marker in secret.get_secret_value().lower()
                for marker in ("replace-with", "change-me")
            ):
                raise ValueError("Placeholder configuration must be replaced")
        if self.app_env == "test" and self.ai_enabled:
            raise ValueError("External AI is disabled in test environments")
        if self.app_env in {"production", "demo"}:
            if not self.session_cookie_secure:
                raise ValueError("Deployed sessions require secure cookies")
            if self.demo_seed:
                raise ValueError("Automatic demo seed is disabled in deployed environments")
            if not all((self.database_url, self.session_secret, self.sensor_token_pepper)):
                raise ValueError("Required deployed configuration is missing")
        if self.app_env == "production" and self.demo_mode:
            raise ValueError("Demo mode is disabled in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
