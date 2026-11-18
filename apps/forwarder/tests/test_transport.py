from urllib.parse import urlunsplit
from uuid import uuid4

import httpx
import pytest
from mediguard_contracts.machine import IngestRequest, IngestRow
from mediguard_forwarder.errors import ForwarderError, Retryable
from mediguard_forwarder.transport import Transport, origin_url, retry
from pydantic import SecretStr


def request():
    return IngestRequest(
        source_session_id=uuid4(),
        batch_id=uuid4(),
        records=(IngestRow(stable_record_key="synthetic", zeek_json="{}"),),
    )


def valid(payload):
    return {
        "schema_version": 1,
        "batch_id": str(payload.batch_id),
        "source_session_id": str(payload.source_session_id),
        "received_at": "2026-11-05T12:00:00Z",
        "input_count": 1,
        "accepted_count": 1,
        "duplicate_count": 0,
        "rejected_count": 0,
        "results": [{"index": 0, "outcome": "accepted", "code": "ok", "event_id": str(uuid4())}],
    }


@pytest.mark.parametrize(
    "change", ["id", "source", "count", "index", "shape", "code", "extension", "version", "missing"]
)
def test_invalid_success_cannot_acknowledge_a_batch(change):
    payload = request()
    data = valid(payload)
    if change == "id":
        data["batch_id"] = str(uuid4())
    elif change == "source":
        data["source_session_id"] = str(uuid4())
    elif change == "count":
        data["accepted_count"] = 0
    elif change == "index":
        data["results"][0]["index"] = 1
    elif change == "shape":
        data["results"][0]["event_id"] = None
    elif change == "code":
        data["results"][0]["code"] = "record_conflict"
    elif change == "extension":
        data["private"] = "response-sentinel"
    elif change == "version":
        data["schema_version"] = True
    else:
        del data["schema_version"]
    transport = Transport(
        "http://127.0.0.1:8000",
        SecretStr("fictional-bearer"),
        client=httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=data))
        ),
    )
    with pytest.raises(ForwarderError):
        transport.ingest(payload)


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 422, 301, 302, 307, 308])
def test_permanent_errors_and_redirects_do_not_retry_or_follow(status):
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(
            status,
            headers={"location": "https://foreign.invalid"},
            content=b"private-error-sentinel",
        )

    transport = Transport(
        "http://127.0.0.1:8000",
        SecretStr("fictional-bearer"),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    with pytest.raises(ForwarderError) as failure:
        retry(lambda: transport.ingest(request()), sleep=lambda _: None)
    assert len(calls) == 1 and "sentinel" not in str(failure.value)


def test_retry_after_and_exponential_jitter_are_respected_without_real_sleep():
    calls, sleeps = [], []
    payload = request()

    def handler(req):
        calls.append(req)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "60"})
        if len(calls) == 2:
            raise httpx.ReadError("private-error-sentinel")
        return httpx.Response(200, json=valid(payload))

    transport = Transport(
        "http://127.0.0.1:8000",
        SecretStr("fictional-bearer"),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert (
        retry(
            lambda: transport.ingest(payload), sleep=sleeps.append, jitter=lambda: 0
        ).accepted_count
        == 1
    )
    assert sleeps == [60, 0.5] and len(calls) == 3


def test_long_retry_after_halts_instead_of_retrying_early():
    transport = Transport(
        "http://127.0.0.1:8000",
        SecretStr("fictional-bearer"),
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(429, headers={"Retry-After": "600"})
            )
        ),
    )
    with pytest.raises(Retryable, match="rate_limited") as failure:
        transport.ingest(request())
    assert failure.value.retry_after == 600


@pytest.mark.parametrize(
    "url",
    [
        "http://remote.invalid",
        urlunsplit(("https", f"{uuid4().hex}:{uuid4().hex}@server.invalid", "", "", "")),
        "https://server.invalid/path",
        "https://server.invalid?secret=bad",
        "file:///private",
    ],
    ids=["remote-http", "embedded-credentials", "path", "query", "file-scheme"],
)
def test_unsafe_origins_are_rejected_before_credentials_can_be_sent(url):
    with pytest.raises(ForwarderError, match="invalid_origin"):
        origin_url(url)


def test_non_json_duplicate_keys_and_oversized_streams_are_rejected():
    for body, content_type in [
        (b"{}", "text/html"),
        (b'{"schema_version":1,"schema_version":1}', "application/json"),
        (b"x" * 1_048_577, "application/json"),
    ]:
        transport = Transport(
            "http://127.0.0.1:8000",
            SecretStr("fictional-bearer"),
            client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda _, content_type=content_type, body=body: httpx.Response(
                        200, headers={"Content-Type": content_type}, content=body
                    )
                )
            ),
        )
        with pytest.raises(ForwarderError):
            transport.ingest(request())


def test_cli_argument_failure_does_not_echo_submitted_values(capsys):
    from mediguard_forwarder.__main__ import SafeParser

    parser = SafeParser()
    with pytest.raises(SystemExit):
        parser.parse_args(["--unrecognized", "private-argument-sentinel"])
    output = capsys.readouterr()
    assert "private-argument-sentinel" not in output.err + output.out
    assert "invalid_arguments" in output.err


@pytest.mark.parametrize("port", ["0", "-1", "65536", "private-port-sentinel"])
def test_cli_rejects_invalid_local_port_before_reading_credentials(monkeypatch, capsys, port):
    from mediguard_forwarder.__main__ import main

    def unexpected_read(*args, **kwargs):
        raise AssertionError("invalid_port_must_not_read_credentials")

    monkeypatch.setattr("sys.argv", ["mediguard-forwarder", "--api-port", port])
    monkeypatch.setattr("mediguard_forwarder.__main__.read_private", unexpected_read)
    if port == "private-port-sentinel":
        with pytest.raises(SystemExit) as result:
            main()
        assert result.value.code == 2
    else:
        assert main() == 1
    output = capsys.readouterr()
    assert "private-port-sentinel" not in output.err + output.out
    assert "invalid_arguments" in output.err or "invalid_api_port" in output.out


def test_expired_source_halts_once_without_reading_error_body_or_retrying():
    calls = []

    class UnreadableBody(httpx.SyncByteStream):
        def __iter__(self):
            raise AssertionError("expired-source response body must not be consumed")

    def handler(req):
        calls.append(req)
        return httpx.Response(410, stream=UnreadableBody())

    transport = Transport(
        "http://127.0.0.1:8000",
        SecretStr("fictional-bearer"),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    try:
        with pytest.raises(ForwarderError, match="^source_expired$"):
            retry(
                lambda: transport.ingest(request()),
                sleep=lambda _: pytest.fail("expiry must not back off"),
            )
        assert len(calls) == 1
    finally:
        transport.close()
