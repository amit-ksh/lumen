"""AI enablement cannot be inferred from a flag or an unrelated provider key.

Child processes receive entirely synthetic environments. These tests never look
up an existing provider credential or open another repository/credential store.
"""

import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


def synthetic_environment() -> dict[str, str]:
    # Winsock/asyncio needs the Windows installation path. Copy only that OS
    # path, never the host environment or any existing provider configuration.
    system_root = os.environ.get("SystemRoot") if os.name == "nt" else None
    return {"SystemRoot": system_root} if system_root else {}


@pytest.mark.parametrize("app_env", ["development", "test", "demo", "production"])
@pytest.mark.parametrize("source", ["constructor", "environment", "dotenv"])
@pytest.mark.parametrize("key_name", ["OPENAI_API_KEY", "GEMINI_API_KEY"])
def test_unreviewed_ai_enablement_is_rejected_everywhere(
    tmp_path: Path, app_env: str, source: str, key_name: str
) -> None:
    provider_key = secrets.token_urlsafe(32)
    session_key = secrets.token_urlsafe(32)
    sensor_key = secrets.token_urlsafe(32)
    env = {
        **synthetic_environment(),
        "APP_ENV": app_env,
        "WEB_ORIGIN": "https://mediguard.example.test",
        "DATABASE_URL": "postgresql+psycopg://unreachable.invalid/not-connected",
        "SESSION_SECRET": session_key,
        "SENSOR_TOKEN_PEPPER": sensor_key,
        key_name: provider_key,
    }
    config = tmp_path / ".env"
    config.write_text("AI_ENABLED=true\n" if source == "dotenv" else "", encoding="utf-8")
    if source == "environment":
        env["AI_ENABLED"] = "true"
    program = """
import json
import sys
from mediguard_api.settings import Settings
from pydantic import ValidationError

kwargs = {"ai_enabled": True} if sys.argv[2] == "constructor" else {}
assert Settings(_env_file=sys.argv[1], ai_enabled=False).ai_enabled is False
try:
    Settings(_env_file=sys.argv[1], **kwargs)
except ValidationError as error:
    assert all("enablement review" in item["msg"] for item in error.errors())
    print(json.dumps({"rejected": True, "message": str(error)}))
else:
    raise AssertionError("Unreviewed external AI must fail closed")
"""
    result = subprocess.run(
        [sys.executable, "-c", program, str(config), source],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["rejected"] is True
    for value in (provider_key, session_key, sensor_key):
        assert value not in result.stdout + result.stderr


@pytest.mark.parametrize("source", ["environment", "dotenv"])
@pytest.mark.parametrize("key_name", ["OPENAI_API_KEY", "GEMINI_API_KEY"])
def test_unrelated_provider_key_does_not_enable_or_enter_runtime(
    tmp_path: Path, source: str, key_name: str
) -> None:
    provider_key = secrets.token_urlsafe(32)
    env = {**synthetic_environment(), "APP_ENV": "test"}
    config = tmp_path / ".env"
    if source == "environment":
        env[key_name] = provider_key
        config.write_text("", encoding="utf-8")
    else:
        config.write_text(f"{key_name}={provider_key}\n", encoding="utf-8")
    program = """
import json
import sys
from fastapi.testclient import TestClient
from mediguard_api.factory import create_app
from mediguard_api.settings import Settings

settings = Settings(_env_file=sys.argv[1], api_allowed_hosts=["testserver"])
assert settings.ai_enabled is False
assert not any("openai" in name or "gemini" in name or "api_key" in name
               for name in Settings.model_fields)
assert not any("openai" in name.lower() or "google.genai" in name.lower()
               for name in sys.modules)
app = create_app(settings)
with TestClient(app) as client:
    response = client.get("/health/live")
    assert response.status_code == 200
    assert client.get("/health/ready").status_code == 503
assert not any("openai" in name.lower() or "google.genai" in name.lower()
               for name in sys.modules)
print(json.dumps({"settings": settings.model_dump(mode="json"),
                  "health": response.json(), "schema": app.openapi()}))
"""
    result = subprocess.run(
        [sys.executable, "-c", program, str(config)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["settings"]["ai_enabled"] is False
    assert data["health"] == {"status": "ok", "stage": "schema"}
    assert provider_key not in result.stdout + result.stderr
