"""Asynchronous cached assistance (ADR-0063) against PostgreSQL: queue, cache, tenancy, expiry.

Synthetic evidence only; the provider is an in-process stub and no network is used.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.ai import jobs, worker
from mediguard_api.ai.claims import fallback_candidate
from mediguard_api.ai.jobs import Identity
from mediguard_api.ai.models import AiAssistanceJob
from mediguard_api.ai.provider import ProviderError, Reply
from mediguard_api.db import transaction
from sqlalchemy import func, select, text

from tests.integration.auth_support import mutation_headers, signin

pytestmark = pytest.mark.postgres

IDENTITY = Identity("gemini", "gemini-test")


class Stub:
    def __init__(self, *, error=None, stall=False):
        self.calls, self.error, self.stall = 0, error, stall

    async def generate(self, evidence):
        self.calls += 1
        if self.stall:
            await asyncio.sleep(60)
        if self.error:
            raise ProviderError(self.error)
        candidate = fallback_candidate(evidence)
        return Reply("gemini-test-1", candidate.model_dump_json().encode())


def enable(env, stub=None):
    stub = stub or Stub()
    env.app.state.assist_provider = stub
    env.app.state.assist_identity = IDENTITY
    return stub


def target(env):
    info = signin(env)
    response = env.client.post(
        "/api/v1/incidents",
        headers=mutation_headers(info),
        json={
            "operation_id": str(uuid4()),
            "title": "Fictional async assistance case",
            "summary": "Human synthetic text must remain outside model facts.",
        },
    )
    assert response.status_code == 200, response.text
    return "/api/v1/incidents/" + response.json()["incident_id"] + "/assistance"


def post(env, path, info=None):
    info = info or signin(env, "analyst")
    return env.client.post(path, params={"kind": "manual"}, headers=mutation_headers(info))


def poll(env, path):
    return env.client.get(path, params={"kind": "manual"})


def rows(env, tenant=None):
    with transaction(env.engine) as session:
        return list(
            session.scalars(
                select(AiAssistanceJob).where(
                    AiAssistanceJob.tenant_id == (tenant or env.scope.tenant_id)
                )
            )
        )


def drain(env, stub, passes=1):
    for _ in range(passes):
        asyncio.run(worker.run_pass(env.engine, stub, env.clock))


def test_disabled_by_default_writes_no_rows_and_calls_no_provider(auth_env):
    path = target(auth_env)
    assert auth_env.app.state.assist_provider is None
    body = post(auth_env, path).json()
    assert body["generation"] == {"state": "disabled", "reason": None, "ai_analysis": None}
    assert rows(auth_env) == []
    assert poll(auth_env, path).json()["generation"]["state"] == "disabled"


def test_post_enqueues_once_and_never_calls_the_provider(auth_env):
    stub = enable(auth_env)
    path = target(auth_env)
    first = post(auth_env, path)
    assert first.status_code == 200, first.text
    assert first.json()["generation"]["state"] == "pending"
    assert first.json()["analysis"]["mode"] == "deterministic"
    post(auth_env, path)
    (row,) = rows(auth_env)
    assert row.state == "pending" and row.request_facts is not None and row.candidate is None
    assert stub.calls == 0


def test_concurrent_posts_share_one_row(auth_env):
    enable(auth_env)
    path = target(auth_env)
    info = signin(auth_env, "analyst")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: post(auth_env, path, info), range(4)))
    assert all(item.status_code == 200 for item in results)
    assert len(rows(auth_env)) == 1


def test_poll_never_enqueues(auth_env):
    enable(auth_env)
    path = target(auth_env)
    body = poll(auth_env, path).json()
    assert body["generation"]["state"] == "not_requested" and rows(auth_env) == []


def test_worker_result_is_cached_validated_and_replayed_without_a_provider_call(auth_env):
    stub = enable(auth_env)
    path = target(auth_env)
    post(auth_env, path)
    drain(auth_env, stub)
    assert stub.calls == 1
    (row,) = rows(auth_env)
    assert row.state == "succeeded" and row.request_facts is None and row.candidate is not None
    assert row.model_version == "gemini-test-1"
    for response in (poll(auth_env, path), post(auth_env, path)):
        generation = response.json()["generation"]
        assert generation["state"] == "succeeded"
        assert generation["ai_analysis"]["mode"] == "ai_assisted"
        assert response.json()["analysis"]["mode"] == "deterministic"
    drain(auth_env, stub)
    assert stub.calls == 1 and len(rows(auth_env)) == 1


def test_tampered_cache_is_revalidated_on_read(auth_env):
    stub = enable(auth_env)
    path = target(auth_env)
    post(auth_env, path)
    drain(auth_env, stub)
    with transaction(auth_env.engine) as session:
        session.execute(
            text(
                "UPDATE ai_assistance_jobs SET candidate = jsonb_set(candidate, "
                "'{facts_sha256}', to_jsonb(repeat('a', 64))) WHERE tenant_id = :t"
            ),
            {"t": auth_env.scope.tenant_id},
        )
    generation = poll(auth_env, path).json()["generation"]
    assert generation == {"state": "rejected", "reason": "stale_evidence", "ai_analysis": None}


def test_rate_limited_gets_exactly_one_retry(auth_env):
    stub = enable(auth_env, Stub(error="rate_limited"))
    path = target(auth_env)
    post(auth_env, path)
    drain(auth_env, stub)
    (row,) = rows(auth_env)
    assert row.state == "pending" and row.attempts == 1 and row.available_at > auth_env.clock()
    auth_env.clock.now += timedelta(seconds=40)
    drain(auth_env, stub)
    (row,) = rows(auth_env)
    assert (row.state, row.reason, row.attempts) == ("failed", "rate_limited", 2)
    assert row.request_facts is None and stub.calls == 2
    assert poll(auth_env, path).json()["generation"]["reason"] == "rate_limited"


def test_timeout_is_not_retried_and_clears_the_facts(auth_env, monkeypatch):
    monkeypatch.setattr(worker, "JOB_BUDGET_SECONDS", 0.05)
    stub = enable(auth_env, Stub(stall=True))
    path = target(auth_env)
    post(auth_env, path)
    drain(auth_env, stub)
    (row,) = rows(auth_env)
    assert (row.state, row.reason, row.attempts) == ("failed", "timeout", 1)
    assert row.request_facts is None and row.candidate is None


def test_expired_lease_is_reclaimed_and_the_attempts_cap_holds(auth_env):
    stub = enable(auth_env)
    path = target(auth_env)
    post(auth_env, path)
    claim = worker.claim_one(auth_env.engine, auth_env.scope.tenant_id, auth_env.clock())
    assert claim is not None and claim.attempts == 1
    # While the lease is live, nothing else may take this tenant's job.
    assert worker.claim_one(auth_env.engine, auth_env.scope.tenant_id, auth_env.clock()) is None
    auth_env.clock.now += timedelta(seconds=60)
    again = worker.claim_one(auth_env.engine, auth_env.scope.tenant_id, auth_env.clock())
    assert again is not None and again.attempts == 2 and again.token != claim.token
    # The first worker lost its lease: its late result must not overwrite anything.
    assert (
        worker._finish(  # noqa: SLF001
            auth_env.engine,
            claim,
            auth_env.clock(),
            candidate=None,
            model_version=None,
            state="failed",
            reason="timeout",
            retry=False,
        )
        is False
    )
    auth_env.clock.now += timedelta(seconds=60)
    assert worker.claim_one(auth_env.engine, auth_env.scope.tenant_id, auth_env.clock()) is None
    (row,) = rows(auth_env)
    assert (row.state, row.reason, row.request_facts) == ("failed", "lease_lost", None)
    assert stub.calls == 0


def test_a_new_digest_supersedes_older_pending_jobs(auth_env):
    enable(auth_env)
    path = target(auth_env)
    post(auth_env, path)
    incident = UUID(path.split("/")[-2])
    with transaction(auth_env.engine) as session:
        session.execute(
            text("UPDATE ai_assistance_jobs SET facts_sha256 = :d WHERE tenant_id = :t"),
            {"d": "b" * 64, "t": auth_env.scope.tenant_id},
        )
    post(auth_env, path)
    states = sorted((row.state, row.reason) for row in rows(auth_env))
    assert states == [("failed", "superseded"), ("pending", None)]
    assert any(row.incident_id == incident for row in rows(auth_env))


@pytest.mark.parametrize(
    "authority,status", [("viewer", 403), ("foreign", 404), ("anonymous", 401)]
)
def test_authorization_and_tenant_isolation(auth_env, authority, status):
    enable(auth_env)
    path = target(auth_env)
    if authority == "anonymous":
        auth_env.client.cookies.clear()
        info = {"csrf_token": "none"}
    elif authority == "viewer":
        info = signin(auth_env, "viewer")
    else:
        info = signin(auth_env, "foreign", tenant="lab-b")
    assert post(auth_env, path, info).status_code == status
    assert poll(auth_env, path).status_code == status
    assert rows(auth_env) == [] and rows(auth_env, auth_env.foreign_scope.tenant_id) == []


def test_expiry_and_erasure_purge_are_tenant_scoped(auth_env):
    enable(auth_env)
    path = target(auth_env)
    post(auth_env, path)
    now = auth_env.clock()
    with transaction(auth_env.engine) as session:
        assert jobs.purge_expired(session, auth_env.scope, now) == 0
        assert jobs.purge_expired(session, auth_env.foreign_scope, now + timedelta(days=2)) == 0
    with transaction(auth_env.engine) as session:
        assert jobs.purge_tenant(session, auth_env.foreign_scope) == 0
        assert jobs.purge_expired(session, auth_env.scope, now + timedelta(days=2)) == 1
    post(auth_env, path)
    with transaction(auth_env.engine) as session:
        assert jobs.purge_tenant(session, auth_env.scope) == 1
        count = session.scalar(select(func.count()).select_from(AiAssistanceJob))
    assert count == 0


def test_database_refuses_facts_in_a_terminal_state_and_candidates_outside_success(auth_env):
    enable(auth_env)
    path = target(auth_env)
    post(auth_env, path)
    from sqlalchemy.exc import IntegrityError

    for statement in (
        "UPDATE ai_assistance_jobs SET state = 'failed', reason = 'timeout'",
        "UPDATE ai_assistance_jobs SET candidate = '{}'::jsonb",
        "UPDATE ai_assistance_jobs SET state = 'running'",
        "UPDATE ai_assistance_jobs SET attempts = 3",
        "UPDATE ai_assistance_jobs SET reason = 'surprise'",
    ):
        with pytest.raises(IntegrityError):
            with transaction(auth_env.engine) as session:
                session.execute(text(statement))
