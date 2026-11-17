"""Synthetic-only operator delivery; live receiver evidence is recorded separately."""

import json
import secrets
import ssl
from pathlib import Path
from typing import Any

import httpx
import pytest
from mediguard_runtime.private_files import read_private, write_private_once

from scripts import siem_demo
from scripts.siem_demo import ENDPOINT, INDEX, DeliveryError, deliver, fixture_document


@pytest.mark.parametrize("created", [True, False])
def test_create_and_replay_read_back_exact_source(created: bool) -> None:
    document = fixture_document()
    requests: list[httpx.Request] = []

    def receiver(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "PUT":
            assert request.content == document
            assert request.url.params["include_source_on_error"] == "false"
            return httpx.Response(201 if created else 409)
        return httpx.Response(200, content=document)

    with httpx.Client(base_url=ENDPOINT, transport=httpx.MockTransport(receiver)) as client:
        assert deliver(client, document) == ("verified_created" if created else "verified_existing")
        assert deliver(client, document) == ("verified_created" if created else "verified_existing")
    assert requests[0].url.path == requests[2].url.path
    assert requests[0].url.path.startswith(f"/{INDEX}/_create/")
    assert requests[1].url.path.startswith(f"/{INDEX}/_source/")


@pytest.mark.parametrize("status", [301, 307, 400, 401, 403, 429, 500, 503])
def test_rejection_is_not_success_or_followed(status: int) -> None:
    calls = 0

    def receiver(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status, headers={"Location": "https://example.invalid"})

    with httpx.Client(base_url=ENDPOINT, transport=httpx.MockTransport(receiver)) as client:
        with pytest.raises(DeliveryError, match="receiver_rejected"):
            deliver(client, fixture_document())
    assert calls == 1


@pytest.mark.parametrize("readback", [b"{}", b"not-json", b"x" * 32_769])
def test_create_conflict_requires_bounded_exact_readback(readback: bytes) -> None:
    def receiver(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            return httpx.Response(409)
        return httpx.Response(200, content=readback)

    with httpx.Client(base_url=ENDPOINT, transport=httpx.MockTransport(receiver)) as client:
        with pytest.raises(DeliveryError):
            deliver(client, fixture_document())


def test_transport_failure_has_fixed_error_without_response_or_credentials() -> None:
    def receiver(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("untrusted error text", request=request)

    with httpx.Client(base_url=ENDPOINT, transport=httpx.MockTransport(receiver)) as client:
        with pytest.raises(DeliveryError, match="^delivery_unverified$"):
            deliver(client, fixture_document())


def test_only_packaged_reviewed_synthetic_metadata_is_built() -> None:
    first = fixture_document()
    assert first == fixture_document()
    body = json.loads(first)
    assert body["ecs"]["version"] == "9.2.0"
    assert body["MediGuard"]["fixture_id"] == "metadata-v1-normal"
    assert body["MediGuard"]["data_scope"] == "synthetic_lab"
    assert body["MediGuard"]["source_type"] == "fixture"
    assert body["MediGuard"]["severity"] is None
    assert body["source"]["ip"] == "192.0.2.11"
    assert body["destination"]["ip"] == "198.51.100.20"


def test_authorization_precedes_private_reads_or_network(tmp_path: Path) -> None:
    with pytest.raises(DeliveryError, match="explicit_local_synthetic_authorization_required"):
        siem_demo.run(tmp_path / "nonexistent", authorize=False)


@pytest.mark.parametrize("failure", [False, True])
def test_durable_intent_before_io_and_private_result_afterward(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: bool
) -> None:
    directory = tmp_path / "private"
    credential = secrets.token_urlsafe(40).replace("-", "A").replace("_", "B")
    write_private_once(directory / "api-key.txt", credential.encode())
    write_private_once(directory / "http-ca.crt", b"test CA is supplied by the unit test")
    context = ssl.create_default_context()
    monkeypatch.setattr(ssl, "create_default_context", lambda **kwargs: context)
    client_type = httpx.Client

    def receiver(request: httpx.Request) -> httpx.Response:
        intents = list(directory.glob("*.intent.json"))
        assert len(intents) == 1
        assert json.loads(read_private(intents[0], durable=True))["outcome"] == "intent"
        assert not list(directory.glob("*.result.json"))
        assert request.headers["Authorization"] == f"ApiKey {credential}"
        if failure:
            raise httpx.ReadTimeout("sensitive remote error", request=request)
        return (
            httpx.Response(201)
            if request.method == "PUT"
            else httpx.Response(200, content=fixture_document())
        )

    def client_factory(**kwargs: Any) -> httpx.Client:
        assert kwargs["trust_env"] is False
        assert kwargs["follow_redirects"] is False
        assert kwargs["verify"] is context
        return client_type(**kwargs, transport=httpx.MockTransport(receiver))

    monkeypatch.setattr(httpx, "Client", client_factory)
    if failure:
        with pytest.raises(DeliveryError, match="^delivery_unverified$"):
            siem_demo.run(directory, authorize=True)
    else:
        assert siem_demo.run(directory, authorize=True) == "verified_created"
    results = list(directory.glob("*.result.json"))
    assert len(results) == 1
    raw = read_private(results[0], durable=True)
    assert credential.encode() not in raw
    assert b"192.0.2.11" not in raw
    assert json.loads(raw)["outcome"] == ("unverified" if failure else "verified_created")
