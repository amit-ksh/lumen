from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from mediguard_api.main import create_app
from mediguard_api.settings import Settings, get_settings
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    get_settings.cache_clear()
    monkeypatch.setattr("mediguard_api.main.get_settings", lambda: Settings(_env_file=None))


def test_liveness_does_not_claim_domain_readiness() -> None:
    app = create_app(Settings(_env_file=None, database_url=None, api_allowed_hosts=["testserver"]))
    with TestClient(app) as client:
        assert client.get("/health/live").json() == {"status": "ok", "stage": "schema"}
        assert client.get("/health/ready").status_code == 503


def test_readiness_hides_database_errors() -> None:
    app = create_app(Settings(_env_file=None, database_url=None, api_allowed_hosts=["testserver"]))
    with TestClient(app) as client:
        engine = MagicMock()
        engine.connect.side_effect = OperationalError("sensitive-sql", {}, Exception("secret"))
        app.state.engine = engine
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "not_ready", "stage": "schema"}
        assert "secret" not in response.text


@pytest.mark.parametrize(
    "overrides",
    [
        {"app_env": "test", "ai_enabled": True},
        {"database_url": "postgresql://replace-with-password"},
        {"app_env": "production", "session_cookie_secure": False},
        {"app_env": "demo", "demo_seed": True},
        {"session_secret": "short"},  # pragma: allowlist secret -- invalid test input
        {"sensor_token_pepper": "short"},
    ],
)
def test_unsafe_settings_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **overrides)
