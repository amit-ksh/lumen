"""Asynchronous cached assistance (ADR-0063): DB-free contract, worker and policy tests.

The PostgreSQL behaviour (claim, lease, tenant isolation, cache replay) is covered by
tests/integration/test_async_assistance.py.
"""

import asyncio
import json
from typing import Any

import pytest
from mediguard_api.ai import assistant, jobs, provider, worker
from mediguard_api.ai.assembly import assemble
from mediguard_api.ai.claims import fallback_candidate
from mediguard_api.ai.provider import ProviderError, Reply
from mediguard_api.ai.workflow import Assistance, Generation
from pydantic import ValidationError
from test_evidence_assembly import AT, aliases, case


def facts():
    return assemble(case(), (), aliases(), AT)


def good_reply(bundle):
    candidate = fallback_candidate(bundle.minimized_evidence)
    return Reply(model_version="gemini-test-1", content=candidate.model_dump_json().encode())


class Stub:
    def __init__(self, *, reply=None, error=None, stall=False):
        self.reply, self.error, self.stall, self.calls = reply, error, stall, 0

    async def generate(self, evidence):
        self.calls += 1
        if self.stall:
            await asyncio.sleep(60)
        if self.error:
            raise ProviderError(self.error)
        return self.reply


def claim_for(bundle, attempts=1):
    return worker.Claim(
        id=jobs.uuid4(),
        tenant_id=jobs.uuid4(),
        token=jobs.uuid4(),
        attempts=attempts,
        facts=bundle.minimized_evidence.model_dump(mode="json"),
        digest=jobs.facts_digest(bundle.minimized_evidence),
    )


@pytest.fixture
def finished(monkeypatch):
    seen: list[dict[str, Any]] = []

    def capture(engine, claim, now, **outcome):
        seen.append(outcome)
        return True

    monkeypatch.setattr(worker, "_finish", capture)
    return seen


def run(bundle, stub, attempts=1):
    from datetime import UTC, datetime

    return asyncio.run(
        worker.process(None, stub, claim_for(bundle, attempts), lambda: datetime.now(UTC))
    )


def test_constants_match_the_design_and_the_eval_harness_budget():
    import json as _json
    from pathlib import Path

    assert provider.WORKER_DEADLINE_SECONDS == 20
    assert provider.WORKER_READ_TIMEOUT_SECONDS == 18
    assert provider.JOB_BUDGET_SECONDS == 30
    assert provider.LEASE_SECONDS == 45
    # The request path keeps its short read timeout; only the worker lengthens it.
    assert provider.READ_TIMEOUT_SECONDS == 5
    limits = _json.loads(
        (Path(__file__).parent / "ai_eval" / "thresholds.json").read_text(encoding="utf-8")
    )
    assert limits["latency_p95_ms_max"]["provider"] == provider.WORKER_DEADLINE_SECONDS * 1000
    assert (
        provider.WORKER_DEADLINE_SECONDS
        <= limits["timeout_seconds"]["provider"]
        <= provider.JOB_BUDGET_SECONDS
    )


def test_policy_version_is_a_digest_that_changes_with_the_policy(monkeypatch):
    before = jobs.policy_version()
    assert len(before) == 64
    monkeypatch.setattr(jobs, "POLICY", jobs.POLICY + " changed")
    assert jobs.policy_version() != before


def test_generation_shape_and_envelope_v2():
    bundle = facts()
    analysis = asyncio.run(assistant.assist(bundle.minimized_evidence))
    ai = assistant.render_candidate(
        bundle.minimized_evidence, fallback_candidate(bundle.minimized_evidence), "gemini-test-1"
    )
    ready = Generation(state="succeeded", reason=None, ai_analysis=ai)
    view = Assistance(bundle=bundle, analysis=analysis, generation=ready)
    assert view.generation.ai_analysis is not None and view.analysis.mode == "deterministic"
    for state in ("pending", "running", "disabled", "not_requested"):
        Generation(state=state, reason=None, ai_analysis=None)
    with pytest.raises(ValidationError):
        Generation(state="succeeded", reason=None, ai_analysis=None)
    with pytest.raises(ValidationError):
        Generation(state="pending", reason=None, ai_analysis=ai)
    with pytest.raises(ValidationError):
        Generation(state="failed", reason=None, ai_analysis=None)
    with pytest.raises(ValidationError):
        Generation(state="pending", reason="timeout", ai_analysis=None)
    with pytest.raises(ValidationError):
        Generation(state="rejected", reason="not-a-reason", ai_analysis=None)
    foreign = ai.model_copy(update={"facts_sha256": "f" * 64})
    with pytest.raises(ValidationError):
        Assistance(
            bundle=bundle,
            analysis=analysis,
            generation=Generation(state="succeeded", reason=None, ai_analysis=foreign),
        )
    with pytest.raises(ValidationError):
        Assistance(bundle=bundle, analysis=ai, generation=ready)


def test_assist_still_serves_the_evaluation_harness_and_deterministic_fallback():
    bundle = facts()
    stub = Stub(reply=good_reply(bundle))
    result = asyncio.run(assistant.assist(bundle.minimized_evidence, provider=stub))
    assert result.mode == "ai_assisted" and result.model_version == "gemini-test-1"
    failing = Stub(error="rate_limited")
    result = asyncio.run(assistant.assist(bundle.minimized_evidence, provider=failing))
    assert result.mode == "deterministic" and result.reason == "rate_limited"


def test_worker_success_stores_only_the_validated_candidate(finished):
    bundle = facts()
    stub = Stub(reply=good_reply(bundle))
    assert run(bundle, stub) == "succeeded"
    (outcome,) = finished
    assert outcome["state"] == "succeeded" and outcome["model_version"] == "gemini-test-1"
    assert outcome["candidate"] == json.loads(
        fallback_candidate(bundle.minimized_evidence).model_dump_json()
    )
    assert outcome["retry"] is False


@pytest.mark.parametrize(
    "error,state,retry",
    [
        ("rate_limited", "failed", True),
        ("unavailable", "failed", True),
        ("timeout", "failed", False),
        ("too_large", "failed", False),
        ("invalid_output", "rejected", False),
        ("blocked", "rejected", False),
    ],
)
def test_worker_maps_provider_errors_and_retries_only_transient_ones(finished, error, state, retry):
    assert run(facts(), Stub(error=error)) in {"failed", "rejected"}
    (outcome,) = finished
    assert (outcome["state"], outcome["reason"], outcome["retry"]) == (state, error, retry)
    assert outcome["candidate"] is None


def test_worker_rejects_a_fabricated_reference_without_keeping_any_model_text(finished):
    bundle = facts()
    marker = "PLANTED-MARKER-7f3a"
    forged = json.loads(fallback_candidate(bundle.minimized_evidence).model_dump_json())
    forged["observed_facts"] = [
        {"ref": "event:" + "0" * 64, "field": "human_status", "value": marker}
    ]
    stub = Stub(reply=Reply("gemini-test-1", json.dumps(forged).encode()))
    assert run(bundle, stub) == "rejected"
    (outcome,) = finished
    assert outcome["state"] == "rejected" and outcome["reason"] == "unsupported_claim"
    assert outcome["candidate"] is None and marker not in repr(outcome)


def test_worker_job_budget_turns_a_stalled_provider_into_timeout(finished, monkeypatch):
    monkeypatch.setattr(worker, "JOB_BUDGET_SECONDS", 0.05)
    assert run(facts(), Stub(stall=True)) == "failed"
    (outcome,) = finished
    assert outcome["reason"] == "timeout" and outcome["retry"] is False


def test_worker_refuses_facts_that_no_longer_match_their_digest(finished):
    bundle = facts()
    claim = claim_for(bundle)
    tampered = worker.Claim(claim.id, claim.tenant_id, claim.token, 1, claim.facts, "a" * 64)
    stub = Stub(reply=good_reply(bundle))
    from datetime import UTC, datetime

    asyncio.run(worker.process(None, stub, tampered, lambda: datetime.now(UTC)))
    (outcome,) = finished
    assert outcome["state"] == "rejected" and outcome["reason"] == "stale_evidence"
    assert stub.calls == 0


def test_ai_worker_exits_zero_and_constructs_nothing_when_ai_is_disabled(monkeypatch, capsys):
    monkeypatch.setenv("AI_PROVIDER", "none")
    monkeypatch.delenv("AI_ENABLED", raising=False)

    def forbidden(*args, **kwargs):
        raise AssertionError("A disabled worker must not open a database engine")

    monkeypatch.setattr(worker, "database_engine", forbidden)
    assert worker.main([]) == 0
    assert "ai_disabled" in capsys.readouterr().out


def test_ai_worker_usage_errors_do_not_echo_arguments(capsys):
    with pytest.raises(SystemExit) as stop:
        worker.main(["--concurrency", "9"])
    assert stop.value.code == 2
    assert "9" not in capsys.readouterr().out.replace("1..4", "")


def test_worker_provider_is_built_with_the_long_read_timeout(tmp_path):
    from mediguard_api.ai.gemini import Gemini
    from pydantic import SecretStr

    default = Gemini(SecretStr("k" * 32), "gemini-test")
    longer = Gemini(
        SecretStr("k" * 32),
        "gemini-test",
        deadline=provider.WORKER_DEADLINE_SECONDS,
        read_timeout=provider.WORKER_READ_TIMEOUT_SECONDS,
    )
    assert default._read_timeout == 5 and longer._read_timeout == 18  # noqa: SLF001


def test_post_bounded_honours_the_read_timeout_parameter(monkeypatch):
    import httpx

    seen: list[httpx.Timeout] = []
    real = httpx.Timeout

    def spy(*args, **kwargs):
        value = real(*args, **kwargs)
        seen.append(value)
        return value

    monkeypatch.setattr(httpx, "Timeout", spy)

    def handler(request):
        return httpx.Response(200, headers={"content-type": "application/json"}, content=b"{}")

    for requested, expected in ((None, 5), (18, 18)):
        kwargs = {} if requested is None else {"read_timeout": requested}
        try:
            asyncio.run(
                provider.post_bounded(
                    "https://example.invalid/x", {}, b"{}", httpx.MockTransport(handler), **kwargs
                )
            )
        except ProviderError:
            pass  # only the configured timeout is under test
        assert seen[-1].read == expected and seen[-1].connect == 3


def test_backup_dump_excludes_job_rows_and_counts_record_them_as_empty(monkeypatch):
    from types import SimpleNamespace

    from mediguard_api.backup import pg, service
    from sqlalchemy.engine import make_url

    seen: dict[str, Any] = {}

    def fake_exec(container, url, args, **kwargs):
        seen["args"] = args
        return SimpleNamespace(returncode=0, stdout=b"dump")

    monkeypatch.setattr(pg, "_exec", fake_exec)
    url = make_url("postgresql+psycopg://u:p@127.0.0.1/db")
    assert pg.dump_database("c", url, "00000003-00000001-1") == b"dump"
    assert "--exclude-table-data=ai_assistance_jobs" in seen["args"]

    class Session:
        def scalars(self, statement):
            return ["ai_assistance_jobs", "users"]

        def scalar(self, statement):
            assert "ai_assistance_jobs" not in str(statement)
            return 7

    assert service.table_counts(Session()) == {"ai_assistance_jobs": 0, "users": 7}
