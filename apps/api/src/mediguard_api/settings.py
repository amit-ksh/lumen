"""Fail-closed configuration for the local bootstrap surface."""

import os
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from mediguard_api.secretstore.sources import LabKvConfig, SecretError, SecretResolver

# Each secret may be given directly (existing env names) or through a *_ref (ADR-0054).
SECRET_REFS = (
    "database_url",
    "session_secret",
    "sensor_token_pepper",
    "session_secret_previous",
    "sensor_token_pepper_previous",
    "mfa_key",
    "sensor_ca_key",
    "sensor_mtls_proxy_key",
    "audit_anchor_access_key",
    "audit_anchor_secret_key",
    "audit_anchor_signing_key",
)
MAX_GRACE = timedelta(days=31)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", case_sensitive=False, hide_input_in_errors=True
    )

    app_env: Literal["development", "test", "demo", "production"] = "development"
    database_url: SecretStr | None = None
    session_secret: SecretStr | None = Field(default=None, min_length=32)
    sensor_token_pepper: SecretStr | None = Field(default=None, min_length=32)
    database_url_ref: str | None = None
    session_secret_ref: str | None = None
    sensor_token_pepper_ref: str | None = None
    # Key rings: the previous key verifies old tokens only until its deadline.
    session_secret_previous: SecretStr | None = Field(default=None, min_length=32)
    session_secret_previous_ref: str | None = None
    session_secret_previous_until: datetime | None = None
    sensor_token_pepper_previous: SecretStr | None = Field(default=None, min_length=32)
    sensor_token_pepper_previous_ref: str | None = None
    # Seals TOTP secrets at rest (ADR-0052). Absent: MFA enrollment is unavailable, not weakened.
    mfa_key: SecretStr | None = Field(default=None, min_length=32)
    mfa_key_ref: str | None = None
    sensor_token_pepper_previous_until: datetime | None = None
    # Sensor mTLS lab (ADR-0053). "required" demands a verified certificate AND the bearer token.
    sensor_mtls_mode: Literal["off", "required"] = "off"
    sensor_mtls_proxy_key: SecretStr | None = Field(default=None, min_length=32)
    sensor_mtls_proxy_key_ref: str | None = None
    sensor_mtls_proxy_peer: Literal["127.0.0.1", "::1"] = "127.0.0.1"
    # Local lab issuing CA: a PEM chain file (issuing certificate first) and its key reference.
    sensor_ca_chain_file: str | None = Field(default=None, max_length=1024)
    sensor_ca_key: SecretStr | None = None
    sensor_ca_key_ref: str | None = None
    # Audit anchoring to a loopback object-lock bucket (ADR-0055). Off unless an endpoint is set.
    audit_anchor_endpoint: str | None = Field(default=None, max_length=200)
    audit_anchor_bucket: str = Field(default="mediguard-audit-anchors", max_length=63)
    audit_anchor_retention_days: int = Field(default=1, ge=1, le=3650)
    audit_anchor_access_key: SecretStr | None = None
    audit_anchor_access_key_ref: str | None = None
    audit_anchor_secret_key: SecretStr | None = None
    audit_anchor_secret_key_ref: str | None = None
    audit_anchor_signing_key: SecretStr | None = None
    audit_anchor_signing_key_ref: str | None = None
    # Optional lab-only OpenBao/Vault KV v2 on loopback; its token is itself a ref.
    lab_kv_addr: str | None = None
    lab_kv_token_ref: str | None = None
    lab_kv_mount: str = "secret"
    session_cookie_secure: bool = True
    ai_enabled: bool = False
    # External AI stays off unless a committed MG-075 review record covers provider and model.
    ai_provider: Literal["none", "gemini", "openai"] = "none"
    ai_model: str | None = Field(default=None, max_length=96)
    ai_key_ref: str | None = Field(default=None, max_length=512)
    ai_review_id: str | None = Field(default=None, max_length=64)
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

    @model_validator(mode="before")
    @classmethod
    def resolve_secret_refs(cls, data: Any) -> Any:
        if not isinstance(data, Mapping):
            return data
        refs = [name for name in SECRET_REFS if data.get(f"{name}_ref")]
        if not refs:
            return data
        merged = dict(data)
        environment = str(merged.get("app_env") or "development").lower()
        try:
            lab_kv = (
                LabKvConfig(
                    str(merged["lab_kv_addr"]),
                    str(merged.get("lab_kv_token_ref") or ""),
                    str(merged.get("lab_kv_mount") or "secret"),
                )
                if merged.get("lab_kv_addr")
                else None
            )
            resolver = SecretResolver(
                environ=os.environ,
                lab_kv=lab_kv,
                lab_allowed=environment in {"development", "test"},
            )
            for name in refs:
                if merged.get(name):
                    raise SecretError(f"{name} and {name}_ref are both set")
                merged[name] = resolver.resolve(str(merged[f"{name}_ref"]))
        except SecretError as error:
            raise ValueError(str(error)) from None
        return merged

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
        for previous, until in (
            (self.session_secret_previous, self.session_secret_previous_until),
            (self.sensor_token_pepper_previous, self.sensor_token_pepper_previous_until),
        ):
            if (previous is None) != (until is None):
                raise ValueError("A previous key requires a grace deadline, and the reverse")
            if until is not None:
                if until.tzinfo is None:
                    raise ValueError("Key grace deadlines must include a time zone")
                if until > datetime.now(UTC) + MAX_GRACE:
                    raise ValueError("Key grace period is longer than 31 days")
        if self.session_secret_previous and self.session_secret is None:
            raise ValueError("A previous session key requires a current session key")
        if self.sensor_token_pepper_previous and self.sensor_token_pepper is None:
            raise ValueError("A previous sensor key requires a current sensor key")
        for secret in (
            self.database_url,
            self.session_secret,
            self.sensor_token_pepper,
            self.session_secret_previous,
            self.sensor_token_pepper_previous,
            self.mfa_key,
            self.sensor_mtls_proxy_key,
        ):
            if secret and any(
                marker in secret.get_secret_value().lower()
                for marker in ("replace-with", "change-me")
            ):
                raise ValueError("Placeholder configuration must be replaced")
        # A flag is not provider/egress approval or a repository-supplied credential.
        # Enabling needs a provider, an explicit key ref and a committed MG-075 review.
        if self.ai_enabled or self.ai_provider != "none":
            from mediguard_api.ai.review import ReviewError, verify_review
            from mediguard_api.secretstore import SecretError, parse_ref

            try:
                if not self.ai_enabled or self.ai_provider == "none" or not self.ai_key_ref:
                    raise ReviewError("incomplete")
                parse_ref(self.ai_key_ref)
                verify_review(self.ai_review_id, self.ai_provider, self.ai_model)
            except (ReviewError, SecretError):
                raise ValueError(
                    "External AI is unavailable pending repository-specific enablement review"
                ) from None
        if self.sensor_mtls_mode == "required" and self.sensor_mtls_proxy_key is None:
            raise ValueError("Required sensor mTLS needs the proxy signing key")
        if self.app_env == "production" and (self.sensor_ca_key or self.sensor_ca_chain_file):
            raise ValueError("The lab certificate authority is disabled in production")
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
