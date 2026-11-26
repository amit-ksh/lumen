import json
import logging
import os
import stat
from pathlib import Path

import httpx
import pytest
from mediguard_api.secretstore import LabKvConfig, SecretError, SecretResolver, parse_ref
from mediguard_api.settings import Settings
from pydantic import ValidationError

# pragma: allowlist nextline secret
SECRET = "fictional-secret-value-" + "x" * 24


def stat_result(mode: int, size: int = 40) -> os.stat_result:
    return os.stat_result((mode, 0, 0, 1, 0, 0, size, 0, 0, 0))


@pytest.mark.parametrize(
    "ref",
    [
        "",
        " env:NAME",
        "env:",
        "env:lower",
        "env:A B",
        "env:" + "A" * 65,
        "ENV:NAME",
        "vault:NAME",
        "file:relative/path",
        "file:/etc/../etc/passwd",
        "file:C:\\secrets\\..\\x",
        "file:/dir/",
        "file:/x\x00y",
        "lab-kv:path",
        "lab-kv:../x#f",
        "lab-kv:a/../b#f",
        "lab-kv:a#bad field",
        "lab-kv:#f",
        "env:NAME" + "A" * 2000,
    ],
)
def test_malformed_refs_are_rejected(ref: str) -> None:
    with pytest.raises(SecretError):
        parse_ref(ref)


def test_valid_refs_parse_and_repr_hides_target() -> None:
    assert parse_ref("env:SESSION_SECRET").target == "SESSION_SECRET"
    assert parse_ref("file:/run/secrets/x").scheme == "file"
    kv = parse_ref("lab-kv:mediguard/sensor#pepper")
    assert (kv.target, kv.field) == ("mediguard/sensor", "pepper")
    assert "run/secrets" not in repr(parse_ref("file:/run/secrets/x"))


def test_env_source_is_explicit_and_missing_is_a_safe_error() -> None:
    resolver = SecretResolver(environ={"WANTED": SECRET, "EMPTY": "  "})
    assert resolver.resolve("env:WANTED").get_secret_value() == SECRET
    for ref in ["env:MISSING", "env:EMPTY"]:
        with pytest.raises(SecretError) as caught:
            resolver.resolve(ref)
        assert "MISSING" not in str(caught.value) and SECRET not in str(caught.value)
    with pytest.raises(SecretError):
        SecretResolver(environ={"BIG": "x" * 70_000}).resolve("env:BIG")


def test_file_source_reads_strips_one_newline_and_bounds_size(tmp_path: Path) -> None:
    path = tmp_path / "secret"
    path.write_text(SECRET + "\n", encoding="utf-8")
    resolver = SecretResolver()
    assert resolver.resolve(f"file:{path}").get_secret_value() == SECRET
    big = tmp_path / "big"
    big.write_bytes(b"x" * (64 * 1024 + 1))
    with pytest.raises(SecretError, match="too large"):
        resolver.resolve(f"file:{big}")
    exact = tmp_path / "exact"
    exact.write_bytes(b"x" * (64 * 1024))
    assert len(resolver.resolve(f"file:{exact}").get_secret_value()) == 64 * 1024
    for name, content in [("empty", b"\n"), ("binary", b"\xff\xfe\x00")]:
        (tmp_path / name).write_bytes(content)
        with pytest.raises(SecretError):
            resolver.resolve(f"file:{tmp_path / name}")
    with pytest.raises(SecretError, match="not available"):
        resolver.resolve(f"file:{tmp_path / 'absent'}")
    with pytest.raises(SecretError, match="regular file"):
        resolver.resolve(f"file:{tmp_path}")


def test_traversal_is_refused_before_any_filesystem_access(tmp_path: Path) -> None:
    calls: list[Path] = []

    def spy(path: Path) -> os.stat_result:
        calls.append(path)
        return stat_result(stat.S_IFREG | 0o600)

    with pytest.raises(SecretError, match="traversal"):
        SecretResolver(stat=spy).resolve(f"file:{tmp_path}/../outside")
    assert calls == []


@pytest.mark.parametrize("mode", [0o604, 0o602, 0o601, 0o644, 0o666, 0o777])
def test_posix_permission_check_refuses_other_access(mode: int, tmp_path: Path) -> None:
    # The check is exercised through an injected stat because Windows file modes are
    # synthetic; on Windows only the injected posix path can prove the policy.
    path = tmp_path / "secret"
    path.write_text(SECRET, encoding="utf-8")
    resolver = SecretResolver(stat=lambda _: stat_result(stat.S_IFREG | mode), platform="posix")
    with pytest.raises(SecretError, match="other users"):
        resolver.resolve(f"file:{path}")


@pytest.mark.parametrize("mode", [0o600, 0o400, 0o640])
def test_posix_private_modes_are_accepted(mode: int, tmp_path: Path) -> None:
    path = tmp_path / "secret"
    path.write_text(SECRET, encoding="utf-8")
    resolver = SecretResolver(stat=lambda _: stat_result(stat.S_IFREG | mode), platform="posix")
    assert resolver.resolve(f"file:{path}").get_secret_value() == SECRET


def test_symlink_is_refused(tmp_path: Path) -> None:
    resolver = SecretResolver(stat=lambda _: stat_result(stat.S_IFLNK | 0o600), platform="posix")
    with pytest.raises(SecretError, match="regular file"):
        resolver.resolve(f"file:{tmp_path / 'link'}")


@pytest.mark.skipif(os.name != "posix", reason="real mode bits exist only on POSIX")
def test_real_world_readable_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "secret"
    path.write_text(SECRET, encoding="utf-8")
    path.chmod(0o644)
    with pytest.raises(SecretError):
        SecretResolver().resolve(f"file:{path}")
    path.chmod(0o600)
    assert SecretResolver().resolve(f"file:{path}").get_secret_value() == SECRET


def kv_transport(seen: list[httpx.Request], *, status: int = 200, body: object | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        payload = body if body is not None else {"data": {"data": {"pepper": SECRET}}}
        return httpx.Response(status, json=payload)

    return httpx.MockTransport(handler)


def kv_resolver(transport: httpx.BaseTransport, **overrides: object) -> SecretResolver:
    config = LabKvConfig("http://127.0.0.1:8200", "env:LAB_TOKEN")
    return SecretResolver(
        environ={"LAB_TOKEN": "fictional-lab-token"},
        lab_kv=config,
        lab_allowed=True,
        transport=transport,
        **overrides,  # type: ignore[arg-type]
    )


def test_lab_kv_reads_kv2_with_token_from_ref() -> None:
    seen: list[httpx.Request] = []
    value = kv_resolver(kv_transport(seen)).resolve("lab-kv:mediguard/sensor#pepper")
    assert value.get_secret_value() == SECRET
    assert str(seen[0].url) == "http://127.0.0.1:8200/v1/secret/data/mediguard/sensor"
    assert seen[0].headers["X-Vault-Token"] == "fictional-lab-token"


@pytest.mark.parametrize(
    "address",
    [
        "http://10.0.0.5:8200",
        "https://vault.example.test",
        "http://127.0.0.1.evil.test",
        # pragma: allowlist nextline secret
        "http://user:pw@127.0.0.1:8200",
        "http://127.0.0.1:8200/v1",
        "ftp://127.0.0.1",
    ],
)
def test_lab_kv_is_loopback_only(address: str) -> None:
    with pytest.raises(SecretError, match="loopback"):
        LabKvConfig(address, "env:LAB_TOKEN")


def test_lab_kv_token_cannot_be_a_lab_kv_ref() -> None:
    with pytest.raises(SecretError):
        LabKvConfig("http://127.0.0.1:8200", "lab-kv:a#b")


def test_lab_kv_disabled_outside_lab_and_failures_are_generic() -> None:
    config = LabKvConfig("http://127.0.0.1:8200", "env:LAB_TOKEN")
    denied = SecretResolver(
        environ={"LAB_TOKEN": "t"}, lab_kv=config, lab_allowed=False, transport=kv_transport([])
    )
    with pytest.raises(SecretError, match="not enabled"):
        denied.resolve("lab-kv:a#pepper")
    for resolver in [
        kv_resolver(kv_transport([], status=403)),
        kv_resolver(kv_transport([], body={"data": {"data": {}}})),
        kv_resolver(kv_transport([], body={"data": {"data": {"pepper": 5}}})),
        kv_resolver(httpx.MockTransport(lambda r: (_ for _ in ()).throw(httpx.ConnectError("x")))),
        kv_resolver(httpx.MockTransport(lambda r: httpx.Response(200, content=b"x" * 70_000))),
    ]:
        with pytest.raises(SecretError) as caught:
            resolver.resolve("lab-kv:a#pepper")
        assert SECRET not in str(caught.value) and "fictional-lab-token" not in str(caught.value)
    redirect = httpx.MockTransport(
        lambda r: httpx.Response(307, headers={"Location": "http://203.0.113.9/"})
    )
    with pytest.raises(SecretError):
        kv_resolver(redirect).resolve("lab-kv:a#pepper")


def test_secrets_never_appear_in_repr_logs_or_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "pepper"
    path.write_text(SECRET, encoding="utf-8")
    monkeypatch.setenv("SESSION_VAR", SECRET + "-session")
    caplog.set_level(logging.DEBUG)
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url=None,
        # pragma: allowlist nextline secret
        session_secret_ref="env:SESSION_VAR",
        sensor_token_pepper_ref=f"file:{path}",
    )
    assert settings.session_secret is not None and settings.sensor_token_pepper is not None
    assert settings.sensor_token_pepper.get_secret_value() == SECRET
    rendered = repr(settings) + str(settings) + json.dumps(settings.model_dump(mode="json"))
    assert SECRET not in rendered and SECRET not in caplog.text
    assert repr(SecretResolver()) == "SecretResolver(<redacted>)"
    assert "fictional-lab-token" not in repr(LabKvConfig("http://127.0.0.1:8200", "env:X"))
    with pytest.raises(ValidationError) as caught:
        # pragma: allowlist nextline secret
        Settings(_env_file=None, session_secret_ref="env:ABSENT_SECRET_VAR")
    assert SECRET not in str(caught.value)


def test_settings_refs_are_backward_compatible_and_exclusive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    direct = Settings(_env_file=None, session_secret="d" * 40)  # existing name still works
    assert direct.session_secret is not None
    monkeypatch.setenv("SESSION_VAR", "e" * 40)
    with pytest.raises(ValidationError, match="both set"):
        Settings(_env_file=None, session_secret="d" * 40, session_secret_ref="env:SESSION_VAR")
    monkeypatch.setenv("SENSOR_REF_VAR", "short")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, sensor_token_pepper_ref="env:SENSOR_REF_VAR")


def test_settings_lab_kv_only_in_lab_environments(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LAB_TOKEN", "t")
    common = dict(
        _env_file=None,
        # pragma: allowlist nextline secret
        session_secret_ref="lab-kv:a#s",
        lab_kv_addr="http://127.0.0.1:8200",
        lab_kv_token_ref="env:LAB_TOKEN",
    )
    for environment in ["demo", "production"]:
        with pytest.raises(ValidationError, match="not enabled"):
            Settings(app_env=environment, **common)  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="loopback"):
        Settings(app_env="test", **{**common, "lab_kv_addr": "http://10.1.1.1:8200"})  # type: ignore[arg-type]


def test_previous_key_requires_deadline_and_bounded_grace() -> None:
    from datetime import UTC, datetime, timedelta

    base = dict(_env_file=None, session_secret="a" * 40)
    with pytest.raises(ValidationError, match="grace deadline"):
        Settings(session_secret_previous="b" * 40, **base)  # type: ignore[arg-type]
    soon = datetime.now(UTC) + timedelta(hours=2)
    ok = Settings(session_secret_previous="b" * 40, session_secret_previous_until=soon, **base)  # type: ignore[arg-type]
    assert ok.session_secret_previous is not None
    for until, message in [
        (datetime.now(UTC) + timedelta(days=60), "31 days"),
        (datetime(2030, 1, 1), "time zone"),
    ]:
        with pytest.raises(ValidationError, match=message):
            Settings(
                session_secret_previous="b" * 40,
                session_secret_previous_until=until,
                **base,  # type: ignore[arg-type]
            )
