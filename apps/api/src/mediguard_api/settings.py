"""Fail-closed configuration for the local bootstrap surface."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", case_sensitive=False, hide_input_in_errors=True
    )

    app_env: Literal["development", "test", "demo", "production"] = "development"
    database_url: SecretStr | None = None
    session_secret: SecretStr | None = Field(default=None, min_length=32)
    sensor_token_pepper: SecretStr | None = Field(default=None, min_length=32)
    session_cookie_secure: bool = True
    ai_enabled: bool = False
    demo_mode: bool = False
    demo_seed: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    web_origin: str = "http://127.0.0.1:3000"
    api_allowed_hosts: list[str] = Field(
        default_factory=lambda: ["127.0.0.1", "localhost"], min_length=1, max_length=10
    )
    session_ttl_seconds: int = Field(default=1800, ge=60, le=28_800)

    @property
    def development_web_port(self) -> int:
        origin = urlsplit(self.web_origin)
        port = origin.port or 80
        if (
            origin.scheme != "http"
            or origin.hostname not in {"127.0.0.1", "localhost"}
            or not 1024 <= port <= 65535
        ):
            raise ValueError(
                "Local web tasks require an HTTP loopback WEB_ORIGIN on port 1024..65535"
            )
        return port

    @model_validator(mode="after")
    def validate_boundaries(self) -> "Settings":
        origin = urlsplit(self.web_origin)
        if (
            origin.scheme not in {"http", "https"}
            or not origin.hostname
            or origin.username
            or origin.password
            or origin.query
            or origin.fragment
            or origin.path
        ):
            raise ValueError("Browser origin must be an exact HTTP(S) origin without a path")
        if "*" in "".join(self.api_allowed_hosts) or any(
            not host or "/" in host or ":" in host for host in self.api_allowed_hosts
        ):
            raise ValueError("API hosts must be explicit host names")
        if self.app_env in {"demo", "production"} and origin.scheme != "https":
            raise ValueError("Deployed browser origin requires HTTPS")
        if not self.session_cookie_secure and origin.hostname not in {"localhost", "127.0.0.1"}:
            raise ValueError("Insecure cookies are restricted to loopback development")
        for secret in (self.database_url, self.session_secret, self.sensor_token_pepper):
            if secret and any(
                marker in secret.get_secret_value().lower()
                for marker in ("replace-with", "change-me")
            ):
                raise ValueError("Placeholder configuration must be replaced")
        # A flag is not provider/egress approval or a repository-supplied credential.
        # No reviewed provider adapter exists yet; fail closed in every environment.
        if self.ai_enabled:
            raise ValueError(
                "External AI is unavailable pending repository-specific enablement review"
            )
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


def local_settings(root: Path) -> Settings:
    class LocalSettings(Settings):
        model_config = SettingsConfigDict(env_file=root / ".env")

    return LocalSettings()
