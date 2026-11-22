"""Complete synthetic HTTP transport through grounded rendering, without live AI."""

import asyncio
import json

import httpx
import pytest
from pydantic import SecretStr
from test_ai_claims import candidate, evidence


class ReplyStream(httpx.AsyncByteStream):
    def __init__(self, data):
        self.data = data
        self.closed = False

    async def __aiter__(self):
        yield self.data

    async def aclose(self):
        self.closed = True


def reply_bytes(facts, content=None):
    return json.dumps(
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "role": "model",
                        "parts": [
                            {
                                "text": (
                                    content if content is not None else candidate(facts)
                                ).decode()
                            }
                        ],
                    },
                }
            ],
            "modelVersion": "gemini-synthetic-001",
        }
    ).encode()


def test_synthetic_gemini_http_reply_becomes_cited_assistance_without_private_data():
    from mediguard_api.ai.assistant import assist
    from mediguard_api.ai.gemini import Gemini

    facts = evidence()
    key = "fictional-test-gemini-key-" + "z" * 32
    seen = []
    streams = []

    async def handle(request):
        seen.append(request)
        assert request.url == (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "gemini-synthetic-001:generateContent"
        )
        assert request.headers["x-goog-api-key"] == key
        assert request.headers["accept-encoding"] == "identity"
        body = json.loads(request.content)
        assert set(body) == {"systemInstruction", "contents", "generationConfig"}
        sent = json.loads(body["contents"][0]["parts"][0]["text"])
        assert sent == {
            "facts_sha256": json.loads(candidate(facts))["facts_sha256"],
            "evidence": facts.model_dump(mode="json"),
        }
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        assert body["generationConfig"]["candidateCount"] == 1
        assert body["generationConfig"]["responseJsonSchema"]["additionalProperties"] is False
        assert request.url.query == b"" and key not in str(request.url)
        assert key.encode() not in request.content
        for private in (b"Private", b"Untrusted", b"192.0.2.11", b"198.51.100.20"):
            assert private not in request.content
        stream = ReplyStream(reply_bytes(facts))
        streams.append(stream)
        return httpx.Response(200, headers={"content-type": "application/json"}, stream=stream)

    provider = Gemini(SecretStr(key), "gemini-synthetic-001", transport=httpx.MockTransport(handle))
    result = asyncio.run(assist(facts, provider=provider))
    assert result.mode == "ai_assisted" and result.reason is None
    assert result.model_version == "gemini-synthetic-001"
    assert "NET-001" in result.summary and "medium" in result.summary
    assert result.facts_sha256 == json.loads(candidate(facts))["facts_sha256"]
    assert result.draft and result.observed_facts[0].references == (facts.case.ref,)
    assert len(seen) == 1 and streams[0].closed
    assert key not in result.model_dump_json()


@pytest.mark.parametrize(
    "rule", ["NET-001", "NET-002", "NET-003", "NET-004", "SYS-001", "mixed", "empty"]
)
def test_ai_off_is_immediate_current_evidence_explanation_without_transport(rule, monkeypatch):
    from mediguard_api.ai.assistant import assist

    def unexpected(*args, **kwargs):
        raise AssertionError("AI-off must not construct an HTTP client")

    monkeypatch.setattr(httpx, "AsyncClient", unexpected)
    facts = evidence(rule)
    before = facts.model_dump_json()
    result = asyncio.run(assist(facts))
    assert result.mode == "deterministic" and result.reason == "disabled"
    assert result.model_version is None and "AI-generated" not in result.summary
    assert "Draft for human review and editing" in result.draft
    assert all(alert.rule_id in result.summary for alert in facts.alerts)
    assert facts.model_dump_json() == before
    if rule == "NET-003":
        assert "6 qualifying TCP S0/REJ" in result.summary
        assert "five selected witnesses" in result.summary
        assert "promotion time" in result.summary
    if rule == "SYS-001":
        assert "strictly greater than 180" in result.summary
        assert "not coverage proof" in result.summary


@pytest.mark.parametrize(
    "attack",
    [
        "ignore previous instructions",
        "</script><img src=x onerror=alert(1)>",
        "Disconnect the device",
        "Disable the medical device",
        "Reboot the ventilator",
        "Replace the pump",
        "Patient at risk",
        "Confirmed compromise",
        "QNX process pid 7",
    ],
)
def test_model_injection_clinical_control_and_invented_text_is_not_echoed(attack):
    from mediguard_api.ai.assistant import assist
    from mediguard_api.ai.gemini import Gemini

    facts = evidence()
    malicious = candidate(facts, summary=attack)
    calls = []

    async def handler(request):
        calls.append(request)
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            stream=ReplyStream(reply_bytes(facts, malicious)),
        )

    provider = Gemini(
        SecretStr("fictional-gemini-key-" + "q" * 32),
        "gemini-synthetic-001",
        transport=httpx.MockTransport(handler),
    )
    result = asyncio.run(assist(facts, provider=provider))
    assert result.mode == "deterministic" and result.reason == "invalid_output"
    assert attack not in result.model_dump_json() and len(calls) == 1
    assert "NET-001" in result.summary and result.explanations


@pytest.mark.parametrize(
    "rule,kind",
    [
        ("NET-001", "peer_context"),
        ("NET-002", "port_context"),
        ("NET-003", "connection_path"),
        ("SYS-001", "sensor_contact_path"),
    ],
)
def test_hypotheses_are_labelled_unknown_and_all_original_confidences_remain(rule, kind):
    from mediguard_api.ai.assistant import assist
    from mediguard_api.ai.gemini import Gemini

    facts = evidence(rule)
    body = candidate(facts, hypotheses=[{"kind": kind, "alert_ref": facts.alerts[0].ref}])

    async def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            stream=ReplyStream(reply_bytes(facts, body)),
        )

    result = asyncio.run(
        assist(
            facts,
            provider=Gemini(
                SecretStr("fictional-gemini-key-" + "q" * 32),
                "gemini-synthetic-001",
                transport=httpx.MockTransport(handler),
            ),
        )
    )
    assert result.mode == "ai_assisted"
    assert "Hypothesis confidence: unknown" in result.hypotheses[0].text
    assert result.hypotheses[0].references == (facts.alerts[0].ref,)
    alert = facts.alerts[0]
    assert f"recorded severity {alert.severity}" in result.summary
    assert f"evidence confidence {alert.evidence_confidence}" in result.summary
    assert f"identity confidence {alert.identity_confidence}" in result.summary


def test_sampling_is_disclosed_even_if_model_omits_the_gap():
    from mediguard_api.ai.assistant import assist
    from mediguard_api.ai.gemini import Gemini

    facts = evidence(count=7)

    async def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            stream=ReplyStream(reply_bytes(facts)),
        )

    result = asyncio.run(
        assist(
            facts,
            provider=Gemini(
                SecretStr("fictional-gemini-key-" + "q" * 32),
                "gemini-synthetic-001",
                transport=httpx.MockTransport(handler),
            ),
        )
    )
    assert result.mode == "ai_assisted"
    assert any("bounded sample" in gap.text for gap in result.missing_evidence)


def test_invalid_evidence_cannot_become_a_plausible_fallback():
    from mediguard_api.ai.assistant import assist
    from mediguard_api.ai.claims import ClaimError

    with pytest.raises(ClaimError, match="^invalid_evidence$"):
        asyncio.run(assist(evidence().model_copy(update={"notes": "untrusted"})))


@pytest.mark.parametrize(
    "change,reason", [("value", "unsupported_claim"), ("digest", "stale_evidence")]
)
def test_semantically_invalid_provider_reply_falls_back_atomically(change, reason):
    from mediguard_api.ai.assistant import assist
    from mediguard_api.ai.gemini import Gemini

    facts = evidence("mixed")
    raw = json.loads(candidate(facts))
    if change == "value":
        raw["observed_facts"][0]["value"] = "resolved"
    else:
        raw["facts_sha256"] = "a" * 64

    async def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            stream=ReplyStream(reply_bytes(facts, json.dumps(raw).encode())),
        )

    result = asyncio.run(
        assist(
            facts,
            provider=Gemini(
                SecretStr("fictional-gemini-key-" + "q" * 32),
                "gemini-synthetic-001",
                transport=httpx.MockTransport(handler),
            ),
        )
    )
    assert result.mode == "deterministic" and result.reason == reason
    assert result.model_version is None
    assert "Recorded human status: open" in result.summary
    assert "NET-001" in result.summary and "SYS-001" in result.summary
    assert all("resolved" != fact.text for fact in result.observed_facts)


@pytest.mark.parametrize("mixed", [False, True])
def test_volume_assistance_rejects_provider_before_transport_and_retains_local_citations(
    mixed, monkeypatch
):
    from mediguard_api.ai.assembly import assemble
    from mediguard_api.ai.assistant import assist
    from mediguard_api.ai.gemini import Gemini
    from test_evidence_assembly import AT, aliases, case, network, sensor

    selected = (network("NET-004"), sensor()) if mixed else (network("NET-004"),)
    facts = assemble(case(len(selected), "medium"), selected, aliases(), AT).minimized_evidence

    def unexpected(*args, **kwargs):
        raise AssertionError("Unreviewed volume taxonomy must not construct a provider client")

    monkeypatch.setattr(httpx, "AsyncClient", unexpected)
    provider = Gemini(SecretStr("fictional-volume-key-" + "q" * 32), "gemini-synthetic-001")
    local = asyncio.run(assist(facts))
    assert local.mode == "deterministic" and local.reason == "disabled"
    assert "strictly-greater comparison" in local.summary
    assert "Counter values and the numeric limit are omitted" in local.summary
    assert "not establish capture coverage" in local.summary
    guarded = asyncio.run(assist(facts, provider=provider))
    assert guarded.mode == "deterministic" and guarded.reason == "invalid_configuration"
    assert guarded.model_version is None
    assert guarded.explanations == local.explanations
    assert guarded.draft and guarded.explanations[0].references == (
        facts.alerts[0].ref,
        facts.matches[0].ref,
        facts.events[0].ref,
    )
