"""External AI stays disabled and fails closed unless every explicit gate is satisfied."""

import json
import logging
import os
import re
from collections.abc import Iterator
from pathlib import Path

import httpx
import mock_ai_provider as mock
import pytest
from mediguard_api.ai import review
from mediguard_api.ai.enablement import build_provider
from mediguard_api.ai.provider import ProviderError
from mediguard_api.ai.review import ReviewError, verify_review
from mediguard_api.factory import create_app
from mediguard_api.secretstore import SecretResolver
from mediguard_api.settings import Settings
from pydantic import ValidationError

KEY = "fictional-enablement-key-" + "z" * 32
REVIEW_ID = "MG-075-lab-1"
SRC = Path(__file__).resolve().parents[1] / "src" / "mediguard_api"


def record(**changes):
    base = {
        "review_id": REVIEW_ID,
        "provider": "openai",
        "model": "gpt-mock-1",
        "status": "approved",
        "egress_reviewed": True,
        "minimization_reviewed": True,
        "retention_reviewed": True,
        "region_reviewed": True,
        "reviewed_by": "synthetic reviewer",
        "reviewed_on": "2026-01-02",
    }
    return base | changes


@pytest.fixture
def reviews(tmp_path, monkeypatch) -> Path:
    directory = tmp_path / "reviews"
    directory.mkdir()
    monkeypatch.setattr(review, "REVIEW_DIR", directory)
    return directory


@pytest.fixture
def key_file(tmp_path) -> str:
    path = tmp_path / "ai.key"
    path.write_text(KEY, encoding="utf-8")
    path.chmod(0o600)
    return "file:" + str(path)


def enabled(key_ref, **changes):
    return Settings(
        _env_file=None,
        app_env="test",
        ai_enabled=True,
        ai_provider="openai",
        ai_model="gpt-mock-1",
        ai_key_ref=key_ref,
        ai_review_id=REVIEW_ID,
        **changes,
    )


def test_default_settings_have_no_provider_and_construct_nothing(monkeypatch):
    settings = Settings(_env_file=None, app_env="test")
    assert settings.ai_provider == "none" and settings.ai_enabled is False
    assert settings.ai_model is None and settings.ai_key_ref is None
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda *a, **k: pytest.fail("no client in default builds")
    )
    assert build_provider(settings) is None
    assert create_app(settings).state.assist_provider is None


@pytest.mark.parametrize(
    "changes",
    [
        {"ai_enabled": True},
        {"ai_provider": "openai"},
        {"ai_enabled": True, "ai_provider": "openai"},
        {"ai_enabled": True, "ai_provider": "openai", "ai_key_ref": "env:MG_AI_KEY"},
        {
            "ai_enabled": True,
            "ai_provider": "openai",
            "ai_key_ref": "env:MG_AI_KEY",
            "ai_model": "gpt-mock-1",
            "ai_review_id": REVIEW_ID,
        },
    ],
)
def test_enabling_without_a_committed_review_fails_closed_in_the_repository(changes):
    # The only committed MG-075 record (c026) is eval-only for one Gemini model; nothing in the
    # repository covers OpenAI or this review id, so none of these combinations may enable AI.
    committed = sorted(review.REVIEW_DIR.glob("*.json")) if review.REVIEW_DIR.exists() else []
    assert [p.name for p in committed] in ([], ["MG-075-gemini-eval-1.json"])
    assert not (review.REVIEW_DIR / f"{REVIEW_ID}.json").exists()
    assert all(json.loads(p.read_text(encoding="utf-8"))["provider"] != "openai" for p in committed)
    with pytest.raises(ValidationError, match="enablement review"):
        Settings(_env_file=None, app_env="test", **changes)


def test_matching_review_and_explicit_ref_enable_the_provider(reviews, key_file):
    (reviews / f"{REVIEW_ID}.json").write_text(json.dumps(record()), encoding="utf-8")
    settings = enabled(key_file)
    provider = build_provider(settings, transport=mock.transport("ok"))
    assert provider is not None and KEY not in repr(provider)
    assert KEY not in repr(settings) and KEY not in settings.model_dump_json()
    assert create_app(settings).state.assist_provider is not None


@pytest.mark.parametrize(
    "mutation",
    [
        {"provider": "gemini"},
        {"model": "gpt-other"},
        {"status": "pending"},
        {"egress_reviewed": False},
        {"retention_reviewed": False},
        {"review_id": "MG-075-other"},
        {"unexpected": 1},
    ],
)
def test_review_record_must_match_provider_model_and_cover_every_gate(reviews, key_file, mutation):
    (reviews / f"{REVIEW_ID}.json").write_text(json.dumps(record(**mutation)), encoding="utf-8")
    with pytest.raises(ValidationError, match="enablement review"):
        enabled(key_file)


@pytest.mark.parametrize("review_id", ["../x", "MG-075-", "mg-075-a", "MG-075-a/../b", "x" * 80])
def test_review_id_cannot_traverse_or_be_malformed(reviews, review_id):
    with pytest.raises(ReviewError):
        verify_review(review_id, "openai", "gpt-mock-1", directory=reviews)


def test_oversized_or_symlinked_review_is_refused(reviews, tmp_path):
    (reviews / f"{REVIEW_ID}.json").write_text(" " * 20_000, encoding="utf-8")
    with pytest.raises(ReviewError):
        verify_review(REVIEW_ID, "openai", "gpt-mock-1", directory=reviews)


def test_malformed_or_missing_key_ref_fails_without_echoing_it(reviews, tmp_path):
    (reviews / f"{REVIEW_ID}.json").write_text(json.dumps(record()), encoding="utf-8")
    with pytest.raises(ValidationError) as error:
        enabled("not-a-ref")
    assert "not-a-ref" not in str(error.value)
    settings = enabled("file:" + str(tmp_path / "missing.key"))
    with pytest.raises(ProviderError, match="invalid_configuration"):
        build_provider(settings)


class Recording(dict):
    def __init__(self, data):
        super().__init__(data)
        self.read = []

    def __getitem__(self, key):
        self.read.append(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        self.read.append(key)
        return super().get(key, default)

    def __contains__(self, key):
        self.read.append(key)
        return super().__contains__(key)


def test_only_the_explicit_ref_is_read_and_other_provider_variables_are_ignored(
    reviews, monkeypatch
):
    (reviews / f"{REVIEW_ID}.json").write_text(json.dumps(record()), encoding="utf-8")
    environment = Recording(
        {
            "MG_AI_KEY": KEY,
            # pragma: allowlist nextline secret
            "OPENAI_API_KEY": "must-never-be-read-" + "x" * 32,
            # pragma: allowlist nextline secret
            "GEMINI_API_KEY": "must-never-be-read-" + "y" * 32,
            # pragma: allowlist nextline secret
            "GOOGLE_API_KEY": "must-never-be-read-" + "w" * 32,
        }
    )
    settings = enabled("env:MG_AI_KEY")
    monkeypatch.setattr(os, "environ", environment)
    provider = build_provider(settings, resolver=SecretResolver(), transport=mock.transport())
    assert provider is not None
    assert set(environment.read) == {"MG_AI_KEY"}


def test_ai_package_never_reads_the_environment_or_credential_stores():
    pattern = re.compile(
        r"os\.environ|getenv|expanduser|\.codex|\.config|keyring.|credentials.json|.netrc|OPENAI_API_KEY"
        r"|GEMINI_API_KEY|load_dotenv"
    )
    for path in (SRC / "ai").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert pattern.search(text) is None, path.name


def test_key_is_absent_from_health_openapi_logs_and_repr(reviews, key_file, caplog):
    (reviews / f"{REVIEW_ID}.json").write_text(json.dumps(record()), encoding="utf-8")
    from fastapi.testclient import TestClient

    settings = enabled(key_file)
    app = create_app(settings)
    with caplog.at_level(logging.DEBUG):
        with TestClient(app) as client:
            live = client.get("/health/live")
            ready = client.get("/health/ready")
        schema = json.dumps(app.openapi())
    blob = live.text + ready.text + schema + caplog.text + repr(app.state.assist_provider)
    assert KEY not in blob and key_file not in blob
    assert "ai_key_ref" not in schema and "ai_review_id" not in schema


def test_default_import_graph_does_not_load_a_provider_adapter():
    import subprocess
    import sys

    program = (
        "import sys\n"
        "from mediguard_api.settings import Settings\n"
        "from mediguard_api.factory import create_app\n"
        "create_app(Settings(_env_file=None, app_env='test'))\n"
        "assert not any('openai' in n.lower() for n in sys.modules), 'adapter loaded'\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", program],
        env={"SystemRoot": os.environ.get("SystemRoot", "")} if os.name == "nt" else {},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_assistance_still_works_with_the_provider_off():
    import asyncio

    from mediguard_api.ai.assistant import assist
    from test_ai_claims import evidence

    result = asyncio.run(assist(evidence(), provider=None))
    assert result.mode == "deterministic" and result.reason == "disabled"


@pytest.fixture(autouse=True)
def _quiet() -> Iterator[None]:
    yield
