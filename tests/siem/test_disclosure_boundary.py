"""Guard the fixture-only disclosure boundary without contacting a receiver or DB."""

import os
import secrets
import ssl
import subprocess
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest
from mediguard_api.exports.schemas import ExportSelection
from mediguard_runtime.private_files import PrivateFileError, read_private, write_private_once
from pydantic import ValidationError

from scripts import siem_demo

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("syntax", ["separate", "equals"])
@pytest.mark.parametrize(
    "option,value",
    [
        ("--event-id", str(UUID(int=11))),
        ("--tenant-id", str(UUID(int=12))),
        ("--receiver-url", "https://example.invalid"),
        ("--document-file", "application-events.json"),
        ("--api-key", None),
    ],
)
def test_operator_cli_rejects_application_selection_before_private_reads(
    tmp_path: Path, option: str, value: str | None, syntax: str
) -> None:
    value = value if value is not None else secrets.token_urlsafe(32)
    arguments = [option, value] if syntax == "separate" else [f"{option}={value}"]
    environment = {
        name: environment_value
        for name in ("SystemRoot", "WINDIR", "PATH")
        if (environment_value := os.getenv(name)) is not None
    }
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.siem_demo",
            "--private-dir",
            str(tmp_path / "no-credentials-exist"),
            "--authorize-local-synthetic",
            *arguments,
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 2
    assert result.stderr == "error: invalid_arguments; use --help for supported options\n"
    assert value not in result.stderr
    assert not result.stdout


@pytest.mark.parametrize(
    "field",
    ["destination", "tenant_id", "sensor_id", "source_context", "ecs_document", "api_key"],
)
def test_csv_selection_cannot_be_extended_into_siem_authority(field: str) -> None:
    untrusted_value = secrets.token_urlsafe(32)
    body: dict[str, object] = {
        "resource": "events",
        "records": [{"kind": "event", "id": str(UUID(int=13))}],
        field: untrusted_value,
    }
    with pytest.raises(ValidationError) as error:
        ExportSelection.model_validate(body)
    assert [(entry["loc"], entry["type"]) for entry in error.value.errors()] == [
        ((field,), "extra_forbidden")
    ]
    assert untrusted_value not in str(error.value)


@pytest.mark.parametrize("failure", ["intent", "result", "transport"])
def test_cli_never_reports_delivery_success_if_receipt_or_transport_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failure: str,
) -> None:
    directory = tmp_path / "private"
    credential = secrets.token_hex(32)
    write_private_once(directory / "api-key.txt", credential.encode())
    write_private_once(directory / "http-ca.crt", b"unit-test CA supplied below")
    context = ssl.create_default_context()
    monkeypatch.setattr(ssl, "create_default_context", lambda **kwargs: context)
    calls: list[str] = []
    client_type = httpx.Client

    def receiver(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        if failure == "transport":
            raise httpx.ReadTimeout(credential, request=request)
        if request.method == "PUT":
            return httpx.Response(201)
        return httpx.Response(200, content=siem_demo.fixture_document())

    def client_factory(**kwargs: Any) -> httpx.Client:
        return client_type(**kwargs, transport=httpx.MockTransport(receiver))

    def persist(path: Path, content: bytes, **kwargs: Any) -> None:
        if path.name.endswith(f".{failure}.json"):
            raise PrivateFileError("unsafe_permissions")
        write_private_once(path, content, **kwargs)

    monkeypatch.setattr(httpx, "Client", client_factory)
    monkeypatch.setattr(siem_demo, "write_private_once", persist)
    monkeypatch.setattr(
        sys,
        "argv",
        ["siem_demo", "--private-dir", str(directory), "--authorize-local-synthetic"],
    )
    assert siem_demo.main() == 1
    output = capsys.readouterr()
    assert credential not in output.out + output.err
    assert "192.0.2.11" not in output.out + output.err
    assert "siem_demo: verified" not in output.out
    if failure == "intent":
        assert calls == []
        assert not list(directory.glob("*.intent.json"))
    elif failure == "result":
        assert calls == ["PUT", "GET"]
        assert len(list(directory.glob("*.intent.json"))) == 1
        assert not list(directory.glob("*.result.json"))
    else:
        assert calls == ["PUT"]
        results = list(directory.glob("*.result.json"))
        assert len(results) == 1
        assert b'"outcome": "unverified"' in read_private(results[0], durable=True)


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["--private-dir"],
        ["--private-dir", "{private}", "--authorize"],
        ["--private", "{private}", "--authorize-local-synthetic"],
        ["--private-dir", "{private}", "--authorize-local-synthetic={canary}"],
        ["--private-dir", "{private}", "{canary}"],
    ],
)
def test_malformed_cli_never_echoes_values_or_calls_delivery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
) -> None:
    canary = secrets.token_urlsafe(32)

    def unexpected_delivery(directory: Path, *, authorize: bool) -> str:
        pytest.fail("invalid arguments must fail before delivery or private reads")

    monkeypatch.setattr(siem_demo, "run", unexpected_delivery)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "siem_demo",
            *[
                argument.replace("{private}", str(tmp_path)).replace("{canary}", canary)
                for argument in arguments
            ],
        ],
    )
    with pytest.raises(SystemExit) as error:
        siem_demo.main()
    assert error.value.code == 2
    output = capsys.readouterr()
    assert output.err == "error: invalid_arguments; use --help for supported options\n"
    assert not output.out
    assert canary not in output.err and str(tmp_path) not in output.err


def test_cli_help_remains_available_without_private_reads(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["siem_demo", "--help"])
    with pytest.raises(SystemExit) as error:
        siem_demo.main()
    assert error.value.code == 0
    output = capsys.readouterr()
    assert "--private-dir" in output.out and "--authorize-local-synthetic" in output.out
    assert not output.err
