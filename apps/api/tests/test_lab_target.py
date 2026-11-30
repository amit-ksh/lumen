import secrets
from pathlib import Path

import pytest
from lumen_api.demo.__main__ import validate_target
from lumen_api.demo.service import SeedError
from lumen_api.lab_target import (
    CONTAINER_MARKER,
    CONTAINER_MARKER_VARIABLE,
    is_lab_host,
    is_private_delivery,
)
from lumen_api.settings import Settings
from lumen_api.tenancy.operator import OperatorError, validate_lab
from pydantic import SecretStr


def settings_for(url: str) -> Settings:
    return Settings(
        _env_file=None,
        app_env="development",
        demo_mode=True,
        database_url=SecretStr(url),
        session_secret=secrets.token_hex(32),
        sensor_token_pepper=secrets.token_hex(32),
    )


@pytest.fixture
def container(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(CONTAINER_MARKER_VARIABLE, CONTAINER_MARKER)


def test_compose_host_is_refused_without_the_container_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(CONTAINER_MARKER_VARIABLE, raising=False)
    url = "postgresql+psycopg://lumen:x@db:5432/lumen_dev"
    assert not is_lab_host("db", 5432)
    with pytest.raises(SeedError):
        validate_target(settings_for(url))
    with pytest.raises(OperatorError):
        validate_lab(settings_for(url))


def test_compose_host_is_accepted_only_with_the_opt_in_and_the_lab_names(
    container: None,
) -> None:
    url = "postgresql+psycopg://lumen:x@db:5432/lumen_dev"
    assert validate_target(settings_for(url))
    validate_lab(settings_for(url))
    assert validate_target(settings_for(url)) == validate_target(
        settings_for("postgresql+psycopg://lumen:x@127.0.0.1:5432/lumen_dev")
    )


@pytest.mark.parametrize(
    "target",
    [
        "postgresql+psycopg://lumen:x@db:5433/lumen_dev",
        "postgresql+psycopg://lumen:x@db:56440/lumen_dev",
        "postgresql+psycopg://lumen:x@db:5432/customer",
        "postgresql+psycopg://customer:x@db:5432/lumen_dev",
        "postgresql+psycopg://lumen:x@db:5432/lumen_dev?sslmode=disable",
        "postgresql+psycopg://lumen:x@db.example.com:5432/lumen_dev",
        "postgresql+psycopg://lumen:x@database:5432/lumen_dev",
        "postgresql+psycopg://lumen:x@10.0.0.5:5432/lumen_dev",
        "postgresql+psycopg://lumen:x@prod-db:5432/lumen_dev",
    ],
)
def test_container_opt_in_still_refuses_anything_that_is_not_the_lab_database(
    container: None, target: str
) -> None:
    with pytest.raises(SeedError):
        validate_target(settings_for(target))
    with pytest.raises(OperatorError):
        validate_lab(settings_for(target))


def test_container_opt_in_does_not_relax_the_environment_gates(container: None) -> None:
    url = "postgresql+psycopg://lumen:x@db:5432/lumen_dev"
    base = settings_for(url)
    for changes in ({"app_env": "production"}, {"ai_enabled": True}, {"demo_mode": False}):
        with pytest.raises(SeedError):
            validate_target(base.model_copy(update=changes))


def test_delivery_without_git_needs_the_container_opt_in_and_no_repository(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "data" / "generated" / "local-demo" / "credentials.json"
    monkeypatch.delenv(CONTAINER_MARKER_VARIABLE, raising=False)
    assert not is_private_delivery(tmp_path, path)  # not a repository, not ignored
    monkeypatch.setenv(CONTAINER_MARKER_VARIABLE, CONTAINER_MARKER)
    assert is_private_delivery(tmp_path, path)
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr("lumen_api.lab_target.subprocess.run", _git_says_not_ignored)
    assert not is_private_delivery(tmp_path, path)  # a repository falls back to git check-ignore


def _git_says_not_ignored(*args: object, **kwargs: object) -> object:
    class Result:
        returncode = 1

    return Result()
