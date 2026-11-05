import os
import secrets
from pathlib import Path
from uuid import uuid4

import pytest
from mediguard_api.demo.__main__ import validate_target
from mediguard_api.demo.bundle import decode_bundle, generate_bundle
from mediguard_api.demo.private_files import (
    MAX_BUNDLE_BYTES,
    PrivateFileError,
    ensure_private_directory,
    read_private,
    write_private_once,
)
from mediguard_api.demo.service import SeedError
from mediguard_api.inventory.schemas import DeviceCreate, SegmentCreate
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.sensors.schemas import SensorCreate
from mediguard_api.settings import Settings
from pydantic import SecretStr, ValidationError


def test_private_file_native_permissions_literal_path_and_no_overwrite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "private [literal] directory" / "credentials.json"
    value = secrets.token_bytes(64)
    write_private_once(path, value)
    assert read_private(path) == value
    with pytest.raises(FileExistsError):
        write_private_once(path, b"replacement")
    assert read_private(path) == value and capsys.readouterr().out == ""


def test_existing_unprotected_directory_is_rejected_without_repair(tmp_path: Path) -> None:
    directory = tmp_path / "existing"
    directory.mkdir(mode=0o755)
    with pytest.raises(PrivateFileError):
        ensure_private_directory(directory)
    assert not (directory / "credentials.json").exists()


def test_hardlinked_secret_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "private" / "credentials.json"
    write_private_once(path, b"synthetic fixture")
    os.link(path, path.with_name("alias.json"))
    with pytest.raises(PrivateFileError):
        read_private(path)


def test_private_bundle_bounds_before_write_and_read(tmp_path: Path) -> None:
    path = tmp_path / "private" / "credentials.json"
    with pytest.raises(PrivateFileError):
        write_private_once(path, b"x" * (MAX_BUNDLE_BYTES + 1))
    assert not path.exists()
    write_private_once(path, b"synthetic fixture")
    path.write_bytes(b"x" * (MAX_BUNDLE_BYTES + 1))
    with pytest.raises(PrivateFileError):
        read_private(path)


def test_bundle_redaction_digest_duplicate_keys_and_key_binding() -> None:
    proofs = SensorProofs(secrets.token_hex(32))
    key = secrets.token_hex(32)
    bundle = generate_bundle(proofs, key)
    raw = bundle.delivery_bytes()
    assert decode_bundle(raw).digest() == bundle.digest()
    safe = str(bundle) + bundle.model_dump_json()
    assert bundle.sensor_token.get_secret_value() not in safe
    assert all(value.get_secret_value() not in safe for value in bundle.passwords.values())
    bundle.verify(proofs, key)
    another = generate_bundle(proofs, key)
    assert another.sensor_token != bundle.sensor_token
    assert all(another.passwords[role] != value for role, value in bundle.passwords.items())
    with pytest.raises(ValueError):
        bundle.verify(SensorProofs(secrets.token_hex(32)), key)
    with pytest.raises(ValueError):
        bundle.verify(proofs, secrets.token_hex(32))
    with pytest.raises(ValueError):
        decode_bundle(b'{"schema_version":1,"schema_version":1}')


@pytest.mark.parametrize(
    "changes",
    [
        {"app_env": "test"},
        {"app_env": "demo"},
        {"app_env": "production"},
        {"demo_mode": False},
        {"ai_enabled": True},
        {"sensor_token_pepper": None},
        {"session_secret": None},
        {"database_url": None},
    ],
)
def test_seed_cli_environment_gates(changes: dict) -> None:
    settings = Settings(
        _env_file=None,
        app_env="development",
        demo_mode=True,
        database_url=SecretStr("postgresql+psycopg://mediguard@127.0.0.1:5432/mediguard_dev"),
        session_secret=secrets.token_hex(32),
        sensor_token_pepper=secrets.token_hex(32),
    )
    with pytest.raises(SeedError):
        validate_target(settings.model_copy(update=changes))


@pytest.mark.parametrize(
    "target",
    [
        "postgresql+psycopg://mediguard@remote.test:5432/mediguard_dev",
        "postgresql+psycopg://mediguard@127.0.0.1:55432/mediguard_dev",
        "postgresql+psycopg://mediguard@127.0.0.1:5432/customer",
        "postgresql+psycopg://customer@127.0.0.1:5432/mediguard_dev",
        "postgresql+psycopg://mediguard@127.0.0.1:5432/mediguard_dev?options=unexpected",
        "sqlite:///mediguard_dev",
    ],
)
def test_seed_cli_rejects_wrong_database_targets(target: str) -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=True,
        database_url=SecretStr(target),
        session_secret=secrets.token_hex(32),
        sensor_token_pepper=secrets.token_hex(32),
    )
    with pytest.raises(SeedError):
        validate_target(settings)


def test_cli_error_does_not_echo_exception_or_secret(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from mediguard_api.demo import __main__ as command

    sentinel = secrets.token_urlsafe(32)

    def invalid_settings():
        raise ValueError(sentinel)

    monkeypatch.setattr(command, "Settings", invalid_settings)
    assert command.main() == 1
    captured = capsys.readouterr()
    assert sentinel not in captured.out + captured.err
    assert "demo_seed_failed" in captured.out


def test_trusted_provisioning_overrides_are_not_http_fields() -> None:
    for schema, payload in [
        (
            DeviceCreate,
            {
                "asset_tag": "DEMO-01",
                "name": "Fictional",
                "profile": "other",
                "device_id": str(uuid4()),
            },
        ),
        (
            SegmentCreate,
            {
                "slug": "demo-a",
                "name": "Fictional",
                "capture_scope": "Synthetic fixtures only",
                "segment_id": str(uuid4()),
            },
        ),
        (
            SensorCreate,
            {
                "slug": "demo-a",
                "name": "Fictional",
                "capture_segment_id": str(uuid4()),
                "prepared_token": "untrusted-sentinel",
            },
        ),
    ]:
        with pytest.raises(ValidationError):
            schema.model_validate(payload)
