"""Bounded provider protocol, cancellation and redaction without live requests."""

import asyncio
import json
import logging
import os
import secrets
import subprocess
import sys

import httpx
import pytest
from mediguard_api.ai.assistant import assist
from mediguard_api.ai.claims import ClaimError
from mediguard_api.ai.gemini import Gemini, ProviderError
from pydantic import SecretStr
from test_ai_assistant import ReplyStream, reply_bytes
from test_ai_claims import evidence

MODEL = "gemini-synthetic-001"
KEY = "fictional-gemini-key-" + "q" * 32


def provider(handler):
    return Gemini(SecretStr(KEY), MODEL, transport=httpx.MockTransport(handler))


@pytest.mark.parametrize(
    "status,code",
    [
        (401, "unavailable"),
        (403, "unavailable"),
        (429, "rate_limited"),
        (500, "unavailable"),
        (503, "unavailable"),
        (302, "unavailable"),
    ],
)
def test_error_or_redirect_never_reads_reflected_secret_or_retries(status, code, caplog):
    facts = evidence()
    calls = []

    class Unreadable(ReplyStream):
        async def __aiter__(self):
            raise AssertionError("Error bodies must not be read")
            yield b""

    stream = Unreadable(KEY.encode())

    async def handler(request):
        calls.append(request)
        return httpx.Response(
            status, headers={"location": "https://unreachable.invalid/"}, stream=stream
        )

    with caplog.at_level(logging.DEBUG):
        result = asyncio.run(assist(facts, provider=provider(handler)))
    assert result.mode == "deterministic" and result.reason == code
    assert len(calls) == 1 and stream.closed
    assert KEY not in caplog.text + result.model_dump_json()


@pytest.mark.parametrize(
    "headers,code",
    [
        ({"content-type": "text/html"}, "invalid_output"),
        ({"content-type": "application/json", "content-encoding": "gzip"}, "invalid_output"),
        ({"content-type": "application/json", "content-length": "65537"}, "too_large"),
        (
            {"content-type": "application/json", "content-length": "99999999999999999999"},
            "too_large",
        ),
        ({"content-type": "application/json", "content-length": "not-a-count"}, "too_large"),
    ],
)
def test_bad_representation_or_declared_size_is_rejected_and_closed(headers, code):
    facts = evidence()
    stream = ReplyStream(reply_bytes(facts))

    async def handler(request):
        return httpx.Response(200, headers=headers, stream=stream)

    result = asyncio.run(assist(facts, provider=provider(handler)))
    assert result.reason == code and result.mode == "deterministic"
    assert stream.closed


@pytest.mark.parametrize("size,accepted", [(65536, True), (65537, False)])
def test_actual_response_byte_bound_includes_chunked_bytes(size, accepted):
    facts = evidence()
    body = reply_bytes(facts)
    stream = ReplyStream(body + b" " * (size - len(body)))

    async def handler(request):
        return httpx.Response(200, headers={"content-type": "application/json"}, stream=stream)

    result = asyncio.run(assist(facts, provider=provider(handler)))
    assert result.mode == ("ai_assisted" if accepted else "deterministic")
    assert result.reason is None if accepted else result.reason == "too_large"
    assert stream.closed


@pytest.mark.parametrize(
    "change,code",
    [
        ("blocked_prompt", "blocked"),
        ("blocked_candidate", "blocked"),
        ("incomplete", "invalid_output"),
        ("multiple", "invalid_output"),
        ("wrong_version", "invalid_output"),
        ("tool", "invalid_output"),
        ("thought", "invalid_output"),
        ("empty_parts", "invalid_output"),
        ("duplicate", "invalid_output"),
        ("invalid_utf8", "invalid_output"),
        ("candidate_too_big", "too_large"),
    ],
)
def test_blocked_incomplete_nontext_or_malformed_response_never_becomes_assistance(change, code):
    facts = evidence()
    wire = json.loads(reply_bytes(facts))
    part = wire["candidates"][0]["content"]["parts"][0]
    if change == "blocked_prompt":
        wire = {"promptFeedback": {"blockReason": "SAFETY"}}
    elif change == "blocked_candidate":
        wire["candidates"][0]["safetyRatings"] = [{"blocked": True}]
    elif change == "incomplete":
        wire["candidates"][0]["finishReason"] = "MAX_TOKENS"
    elif change == "multiple":
        wire["candidates"] *= 2
    elif change == "wrong_version":
        wire["modelVersion"] = "gemini-other-version"
    elif change == "tool":
        part["functionCall"] = {"name": "disable_device"}
    elif change == "thought":
        part["thought"] = True
    elif change == "empty_parts":
        wire["candidates"][0]["content"]["parts"] = []
    elif change == "candidate_too_big":
        part["text"] = " " * 32769
    data = json.dumps(wire).encode()
    if change == "duplicate":
        field = b'"modelVersion": "gemini-synthetic-001"'
        data = data.replace(field, field + b"," + field)
    elif change == "invalid_utf8":
        data = b"\xff"
    stream = ReplyStream(data)

    async def handler(request):
        return httpx.Response(200, headers={"content-type": "application/json"}, stream=stream)

    result = asyncio.run(assist(facts, provider=provider(handler)))
    assert result.mode == "deterministic" and result.reason == code
    assert stream.closed


@pytest.mark.parametrize("phase", ["headers", "dribble"])
def test_total_network_deadline_cancels_headers_and_dribbling_body(phase, monkeypatch):
    facts = evidence()
    monkeypatch.setattr("mediguard_api.ai.gemini.NETWORK_DEADLINE_SECONDS", 0.03)
    streams = []
    requests = []

    class Dribble(ReplyStream):
        async def __aiter__(self):
            while True:
                await asyncio.sleep(0.005)
                yield b" "

    async def handler(request):
        requests.append(request)
        if phase == "headers":
            await asyncio.Event().wait()
        stream = Dribble(b"")
        streams.append(stream)
        return httpx.Response(200, headers={"content-type": "application/json"}, stream=stream)

    async def bounded():
        return await asyncio.wait_for(assist(facts, provider=provider(handler)), timeout=2)

    result = asyncio.run(bounded())
    assert result.mode == "deterministic" and result.reason == "timeout"
    assert len(requests) == 1
    if phase == "dribble":
        assert len(streams) == 1
    assert all(stream.closed for stream in streams)


def test_caller_cancellation_propagates_and_closes_the_body():
    facts = evidence()

    async def run():
        started = asyncio.Event()

        class Waiting(ReplyStream):
            async def __aiter__(self):
                started.set()
                await asyncio.Event().wait()
                yield b""

        stream = Waiting(b"")

        async def handler(request):
            return httpx.Response(200, headers={"content-type": "application/json"}, stream=stream)

        task = asyncio.create_task(assist(facts, provider=provider(handler)))
        await asyncio.wait_for(started.wait(), timeout=2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert stream.closed

    asyncio.run(run())


@pytest.mark.parametrize(
    "model",
    [
        "../models/other",
        "gemini-x?key=secret",
        "https://evil.invalid",
        "gemini-x/other",
        "gemini-X",
        "",
    ],
)
def test_model_cannot_select_a_host_query_or_arbitrary_path(model):
    with pytest.raises(ProviderError, match="^invalid_configuration$"):
        Gemini(SecretStr(KEY), model)


@pytest.mark.parametrize("key", ["", "short", "x" * 513, "x" * 32 + "\r\nsecret", "\u00e9" * 32])
def test_invalid_key_has_fixed_redacted_error_and_no_transport(key):
    with pytest.raises(ProviderError, match="^invalid_configuration$") as error:
        Gemini(SecretStr(key), MODEL)
    assert str(error.value) == "invalid_configuration"


def test_untrusted_full_bundle_is_rejected_before_any_http_call():
    from mediguard_api.ai.assembly import assemble
    from test_evidence_assembly import AT, aliases, case, network

    facts = evidence()
    calls = []

    async def handler(request):
        calls.append(request)
        raise AssertionError("Invalid evidence cannot reach transport")

    with pytest.raises(ClaimError, match="^invalid_evidence$"):
        asyncio.run(
            provider(handler).generate(assemble(case(1, "medium"), (network(),), aliases(), AT))
        )
    with pytest.raises(ClaimError, match="^invalid_evidence$"):
        asyncio.run(provider(handler).generate(facts.model_copy(update={"local_references": []})))
    assert calls == []


def test_request_byte_limit_uses_actual_serialized_payload_before_transport(monkeypatch):
    facts = evidence()
    requests = []

    async def handler(request):
        requests.append(request)
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            stream=ReplyStream(reply_bytes(facts)),
        )

    adapter = provider(handler)
    asyncio.run(adapter.generate(facts))
    size = len(requests[0].content)
    monkeypatch.setattr("mediguard_api.ai.gemini.MAX_REQUEST_BYTES", size)
    asyncio.run(adapter.generate(facts))
    monkeypatch.setattr("mediguard_api.ai.gemini.MAX_REQUEST_BYTES", size - 1)
    with pytest.raises(ProviderError, match="^too_large$"):
        asyncio.run(adapter.generate(facts))
    assert len(requests) == 2


def test_candidate_limit_counts_utf8_bytes_instead_of_characters():
    facts = evidence()
    wire = json.loads(reply_bytes(facts))
    wire["candidates"][0]["content"]["parts"][0]["text"] = "\u00e9" * 16385
    raw = json.dumps(wire, ensure_ascii=False).encode()
    assert len(raw) < 65536

    async def handler(request):
        return httpx.Response(
            200, headers={"content-type": "application/json"}, stream=ReplyStream(raw)
        )

    assert asyncio.run(assist(facts, provider=provider(handler))).reason == "too_large"


def test_optional_signature_and_finite_wire_metadata_are_not_exposed_as_claims():
    facts = evidence()
    wire = json.loads(reply_bytes(facts))
    wire["candidates"][0]["content"]["parts"][0]["thoughtSignature"] = "ZmljdGlvbmFs"
    wire["candidates"][0]["avgLogprobs"] = -0.125

    async def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            stream=ReplyStream(json.dumps(wire).encode()),
        )

    result = asyncio.run(assist(facts, provider=provider(handler)))
    assert result.mode == "ai_assisted"
    assert (
        "ZmljdGlvbmFs" not in result.model_dump_json()
        and "avgLogprobs" not in result.model_dump_json()
    )


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_ignored_wire_metadata_does_not_bypass_the_json_boundary(value):
    facts = evidence()
    wire = json.loads(reply_bytes(facts))
    wire["candidates"][0]["avgLogprobs"] = value

    async def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            stream=ReplyStream(json.dumps(wire).encode()),
        )

    result = asyncio.run(assist(facts, provider=provider(handler)))
    assert result.mode == "deterministic" and result.reason == "invalid_output"


def test_provider_network_error_is_redacted_without_a_retry(caplog):
    facts = evidence()
    calls = []

    async def handler(request):
        calls.append(request)
        raise httpx.ReadError(KEY, request=request)

    with caplog.at_level(logging.DEBUG):
        result = asyncio.run(assist(facts, provider=provider(handler)))
    assert result.reason == "unavailable" and len(calls) == 1
    assert KEY not in result.model_dump_json() + caplog.text


def test_synthetic_ambient_keys_and_proxy_do_not_select_credentials_or_network(tmp_path):
    program = """
import asyncio,json,sys,httpx
from pydantic import SecretStr
from mediguard_api.ai.gemini import Gemini
from mediguard_api.ai.schemas import BundleFacts
facts=BundleFacts.model_validate_json(sys.stdin.buffer.read())
class Stream(httpx.AsyncByteStream):
    async def __aiter__(self): yield b'{}'
async def handler(request):
    assert request.headers['x-goog-api-key']=='fictional-explicit-repository-key'
    return httpx.Response(429,stream=Stream())
async def run():
    try:
        await Gemini(SecretStr('fictional-explicit-repository-key'),'gemini-synthetic-001',
                     transport=httpx.MockTransport(handler)).generate(facts)
    except ValueError as error:
        assert str(error)=='rate_limited'
    else: raise AssertionError('Expected synthetic provider rejection')
asyncio.run(run())
print(json.dumps({'explicit_key_only':True,'proxy_not_used':True}))
"""
    installation = os.environ.get("SystemRoot") if os.name == "nt" else None
    environment = {"SystemRoot": installation} if installation else {}
    environment.update(
        GEMINI_API_KEY=secrets.token_urlsafe(24),
        GOOGLE_API_KEY=secrets.token_urlsafe(24),
        OPENAI_API_KEY=secrets.token_urlsafe(24),
        HTTPS_PROXY="http://127.0.0.1:1",
        SSL_CERT_FILE=str(tmp_path / "nonexistent.pem"),
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", program],
        cwd=tmp_path,
        env=environment,
        input=evidence().model_dump_json(),
        text=True,
        capture_output=True,
        timeout=15,
        check=True,
    )
    assert json.loads(result.stdout) == {"explicit_key_only": True, "proxy_not_used": True}
    assert result.stderr == ""


@pytest.mark.parametrize("key,model", [(KEY, "gemini-" + KEY), ("missing_evidence", MODEL)])
def test_explicit_credential_cannot_also_be_sent_in_url_or_json_body(key, model):
    requests = []

    async def handler(request):
        requests.append(request)
        return httpx.Response(429, stream=ReplyStream(b"{}"))

    adapter = Gemini(SecretStr(key), model, transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError, match="^invalid_configuration$"):
        asyncio.run(adapter.generate(evidence()))
    assert requests == []


@pytest.mark.parametrize("rule", ["NET-001", "NET-003", "SYS-001", "mixed", "empty"])
def test_request_has_small_flat_schema_and_fixed_generation_config(rule):
    from mediguard_api.ai.provider import MAX_REQUEST_BYTES

    facts = evidence(rule)
    seen = []

    async def handler(request):
        seen.append(request)
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            stream=ReplyStream(reply_bytes(facts)),
        )

    asyncio.run(assist(facts, provider=provider(handler)))
    request = seen[0]
    assert len(request.content) <= MAX_REQUEST_BYTES and KEY.encode() not in request.content
    config = json.loads(request.content)["generationConfig"]
    assert config["temperature"] == 0 and isinstance(config["seed"], int)
    assert config["thinkingConfig"] == {"thinkingLevel": "low"}
    assert_schema_is_servable(config["responseJsonSchema"])


FORBIDDEN_KEYS = {
    "maxItems",
    "minItems",
    "maxLength",
    "minLength",
    "pattern",
    "minimum",
    "maximum",
    "format",
    "$defs",
    "$ref",
    "title",
}


def assert_schema_is_servable(schema):
    def walk(node):
        if isinstance(node, dict):
            assert not FORBIDDEN_KEYS & set(node)
            if "enum" in node:
                assert len(node["enum"]) <= 80 and all(len(v) <= 40 for v in node["enum"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    assert len(json.dumps(schema)) < 3000


def test_schema_stays_small_for_the_largest_eval_bundle():
    from ai_eval import runner
    from ai_eval.builders import build_bundle
    from mediguard_api.ai.claims import candidate_response_schema

    sizes = []
    for case in runner.load_cases():
        try:
            facts = build_bundle(case).minimized_evidence
        except ValueError:
            continue
        schema = candidate_response_schema(facts)
        assert_schema_is_servable(schema)
        sizes.append(len(json.dumps(schema)))
    assert sizes


def test_constrained_schema_is_only_a_hint_validation_still_rejects():
    from mediguard_api.ai.claims import ClaimError, candidate_response_schema, validate_candidate
    from test_ai_claims import candidate

    facts = evidence()
    assert "maxItems" not in json.dumps(candidate_response_schema(facts))
    with pytest.raises(ClaimError):
        validate_candidate(candidate(facts, explanations=[]), facts)
