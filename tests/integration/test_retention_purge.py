"""Exercise bounded deletion, durable counters and recovery in owned schemas."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.service import AuditActor, append_audit
from mediguard_api.db import transaction
from mediguard_api.detection.worker import LeaseLost
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import IngestBatch, IngestResult, NetworkEvent
from mediguard_api.retention import purge, service
from mediguard_api.retention.models import RetentionPolicyRevision, RetentionRun
from mediguard_api.retention.schemas import RetentionRetry
from pydantic import ValidationError
from sqlalchemy import insert, select, text
from sqlalchemy.orm import Session

from tests.integration.auth_support import signin
from tests.integration.test_retention_approval import approve, authorized, policy, records, request
from tests.integration.test_retention_eligibility import completed_reviewed_source
from tests.integration.test_retention_eligibility import mature_source as mature_source
from tests.integration.test_retention_eligibility import negative_windows as negative_windows
from tests.integration.test_retention_source_guards import domain_snapshot, mark_expired
from tests.integration.test_retention_storage import policy_values, run_values
from tests.integration.test_retention_storage import source_storage as source_storage
from tests.integration.test_source_completion import complete, ready

pytestmark = pytest.mark.postgres


def state(env, identifier):
    with transaction(env.auth.engine) as session:
        return session.get(RetentionRun, (env.auth.scope.tenant_id, identifier))


def create_run(fixture):
    env, source, _ = fixture
    signin(env.auth)
    return approve(env, request(source))


def pulse(env):
    return purge.run_one(env.auth.engine, env.auth.scope, env.auth.clock)


def until_phase(env, row, target):
    for _ in range(20):
        if state(env, row.id).phase == target:
            return
        assert pulse(env) == "progressed"
    pytest.fail("cleanup did not reach the expected phase")


def retry(env, row, expected=None):
    with authorized(env) as context:
        return service.retry_run(
            context, row.id, RetentionRetry(expected_version=str(expected or row.version)), uuid4()
        )


def test_leaf_order_removes_only_source_targets_and_keeps_fence(negative_windows):
    env, source, _ = negative_windows
    signin(env.auth)
    other = ready(env, simulation_run_id=str(uuid4()))
    assert complete(env, other).status_code == 200
    row = create_run(negative_windows)
    with authorized(env) as context:
        service.update_policy(context, policy(1, None), uuid4())
    before = domain_snapshot(env)
    until_phase(env, row, 9)
    finished = state(env, row.id)
    assert finished.state == "done" and finished.finished_at == env.auth.clock()
    assert finished.attempts == 0 and finished.version == 19
    counters = (
        finished.anchors_removed,
        finished.evaluations_removed,
        finished.tasks_removed,
        finished.results_removed,
        finished.admissions_removed,
        finished.candidates_removed,
        finished.jobs_removed,
        finished.batches_removed,
        finished.events_removed,
    )
    assert counters[0] > 0
    assert counters[1:5] == (27, 28, 9, 9)
    assert counters[6:] == (10, 1, 9)
    after = domain_snapshot(env)
    assert all(
        after[table] == before[table]
        for table in before
        if table
        not in {
            "failure_window_anchors",
            "rule_evaluations",
            "rule_tasks",
            "ingest_results",
            "window_admissions",
            "event_identity_candidates",
            "evaluation_jobs",
            "ingest_batches",
            "network_events",
            "retention_runs",
            "audit_heads",
            "audit_events",
        }
    )
    remaining = env.auth.client.get("/api/v1/events").json()["items"]
    assert [item["source_session_id"] for item in remaining] == [other["id"]]
    path = f"/api/v1/sensor/source-sessions/{source['id']}"
    assert (
        env.auth.client.get(path, headers={"Authorization": "Bearer " + env.token}).status_code
        == 410
    )
    assert len(records(env, "retention.started")) == len(records(env, "retention.completed")) == 1
    assert len(records(env, "retention.progress")) == 8
    assert pulse(env) == "idle"


def test_replay_history_over_500_is_chunked_and_old_lease_cannot_repeat(mature_source):
    env, source, _ = mature_source
    source_id = UUID(source["id"])
    with transaction(env.auth.engine) as session:
        batch = session.scalar(
            select(IngestBatch).where(IngestBatch.source_session_id == source_id)
        )
        original = session.scalar(select(IngestResult).where(IngestResult.batch_id == batch.id))
        ids = [uuid4() for _ in range(505)]
        session.execute(
            insert(IngestBatch),
            [
                dict(
                    id=identifier,
                    tenant_id=batch.tenant_id,
                    sensor_id=batch.sensor_id,
                    source_session_id=source_id,
                    batch_key=uuid4(),
                    request_hash=batch.request_hash,
                    input_count=1,
                    received_at=batch.received_at,
                )
                for identifier in ids
            ],
        )
        session.execute(
            insert(IngestResult),
            [
                dict(
                    tenant_id=batch.tenant_id,
                    batch_id=identifier,
                    source_session_id=source_id,
                    index=0,
                    outcome="duplicate",
                    code="ok",
                    event_id=original.event_id,
                )
                for identifier in ids
            ],
        )
    row = create_run(mature_source)
    until_phase(env, row, 3)
    lease = purge.claim(env.auth.engine, env.auth.scope, env.auth.clock)
    assert isinstance(lease, purge.PurgeLease)
    assert purge.complete(env.auth.engine, lease, env.auth.clock) == 500
    current = state(env, row.id)
    assert current.phase == 3 and current.results_removed == 500
    with pytest.raises(LeaseLost):
        purge.complete(env.auth.engine, lease, env.auth.clock)
    assert state(env, row.id).results_removed == 500
    until_phase(env, row, 7)
    assert state(env, row.id).results_removed == 506
    assert pulse(env) == "progressed"
    current = state(env, row.id)
    assert current.phase == 7 and current.batches_removed == 500
    until_phase(env, row, 9)
    assert state(env, row.id).batches_removed == 506


def test_abandoned_and_concurrent_claims_reject_old_worker(mature_source):
    env, _, _ = mature_source
    row = create_run(mature_source)
    start = Barrier(2)

    def attempt(_):
        start.wait(timeout=5)
        return purge.claim(env.auth.engine, env.auth.scope, env.auth.clock)

    with ThreadPoolExecutor(max_workers=2) as pool:
        actual = list(pool.map(attempt, range(2), timeout=10))
    leases = [lease for lease in actual if isinstance(lease, purge.PurgeLease)]
    assert len(leases) == 1
    prior = leases[0]
    env.auth.clock.now += timedelta(seconds=30)
    current = purge.claim(env.auth.engine, env.auth.scope, env.auth.clock)
    assert isinstance(current, purge.PurgeLease)
    assert current.token != prior.token and current.version > prior.version
    with pytest.raises(LeaseLost):
        purge.complete(env.auth.engine, prior, env.auth.clock)
    with pytest.raises(LeaseLost):
        purge.complete(env.auth.engine, replace(current, version=prior.version), env.auth.clock)
    assert state(env, row.id).phase == 0
    assert purge.complete(env.auth.engine, current, env.auth.clock) == 0
    assert state(env, row.id).phase == 1


def test_lease_expires_after_delete_and_rolls_back_observed_progress(mature_source):
    env, _, _ = mature_source
    row = create_run(mature_source)
    until_phase(env, row, 3)
    lease = purge.claim(env.auth.engine, env.auth.scope, env.auth.clock)
    assert isinstance(lease, purge.PurgeLease)
    before = domain_snapshot(env)
    now = env.auth.clock()
    times = iter((now, now + timedelta(seconds=30)))
    with pytest.raises(LeaseLost):
        purge.complete(env.auth.engine, lease, lambda: next(times))
    assert domain_snapshot(env) == before
    env.auth.clock.now += timedelta(seconds=30)
    until_phase(env, row, 9)
    assert state(env, row.id).results_removed == 1


def test_deferred_fk_commit_failure_exhausts_and_checked_admin_retry_finishes(mature_source):
    env, source, _ = mature_source
    row = create_run(mature_source)
    until_phase(env, row, 8)
    with transaction(env.auth.engine) as session:
        event_id = session.scalar(
            select(NetworkEvent.id).where(
                NetworkEvent.tenant_id == env.auth.scope.tenant_id,
                NetworkEvent.source_session_id == UUID(source["id"]),
            )
        )
        session.execute(
            text(
                "CREATE TABLE synthetic_retention_hold "
                "(event_id uuid REFERENCES network_events (id) "
                "DEFERRABLE INITIALLY DEFERRED)"
            )
        )
        session.execute(
            text("INSERT INTO synthetic_retention_hold VALUES (:event)"), {"event": event_id}
        )
    for index in range(10):
        assert pulse(env) == ("retry_scheduled" if index < 9 else "failed")
        current = state(env, row.id)
        assert current.phase == 8 and current.events_removed == 0 and current.attempts == index + 1
        assert not records(env, "retention.completed")
        env.auth.clock.now += timedelta(minutes=5)
    assert len(records(env, "retention.retry_scheduled")) == 9
    assert len(records(env, "retention.failed")) == 1
    assert pulse(env) == "idle"
    signin(env.auth, "analyst")
    with pytest.raises(ApiError, match="forbidden"):
        retry(env, current)
    signin(env.auth, "foreign", tenant="lab-b")
    with pytest.raises(ApiError, match="not_found"):
        retry(env, current)
    signin(env.auth)
    with pytest.raises(ApiError, match="version_conflict"):
        retry(env, current, current.version - 1)
    with transaction(env.auth.engine) as session:
        session.execute(text("DROP TABLE synthetic_retention_hold"))
    restarted = retry(env, current)
    assert (
        restarted.phase == 8
        and restarted.attempts == 0
        and restarted.version == current.version + 1
    )
    with pytest.raises(ApiError, match="version_conflict"):
        retry(env, current)
    assert pulse(env) == "progressed"
    done = state(env, row.id)
    assert done.state == "done" and done.events_removed == 1
    with pytest.raises(ApiError, match="retry_unavailable"):
        retry(env, done)
    assert len(records(env, "retention.retried")) == len(records(env, "retention.completed")) == 1


def test_run_without_committed_start_audit_cannot_delete(mature_source):
    env, _, _ = mature_source
    mark_expired(mature_source)
    env.auth.clock.now += timedelta(days=30)
    before = domain_snapshot(env)
    assert pulse(env) == "failed"
    after = domain_snapshot(env)
    assert {table for table in before if after[table] != before[table]} == {
        "retention_runs",
        "audit_events",
        "audit_heads",
    }
    assert len(records(env, "retention.failed")) == 1


@pytest.mark.parametrize("value", [1, True, "0", "01", "+1", "9223372036854775808"])
def test_retry_accepts_only_canonical_positive_int64_strings(value):
    with pytest.raises(ValidationError):
        RetentionRetry(expected_version=value)


def test_final_event_delete_confirms_zero_residual_before_finishing(mature_source):
    env, _, _ = mature_source
    row = create_run(mature_source)
    until_phase(env, row, 8)
    lease = purge.claim(env.auth.engine, env.auth.scope, env.auth.clock)
    assert isinstance(lease, purge.PurgeLease)
    assert purge.complete(env.auth.engine, lease, env.auth.clock) == 1
    assert state(env, row.id).state == "done"


def test_cleanup_preserves_positive_evidence_even_with_inconsistent_fence(sensor_env):
    env, source, completion = completed_reviewed_source(sensor_env, "failures")
    values = run_values((env, source, completion))
    with transaction(env.auth.engine) as session:
        session.add(RetentionPolicyRevision(**policy_values(env.auth)))
        session.flush()
        session.add(RetentionRun(**values))
        append_audit(
            session,
            env.auth.scope,
            actor=AuditActor(actor_type="user", user_id=env.auth.ids["admin"]),
            action="retention.started",
            resource_type="retention_run",
            resource_id=values["id"],
            request_id=uuid4(),
        )
    env.auth.clock.now = values["fenced_at"]
    before = domain_snapshot(env)
    assert pulse(env) == "failed"
    after = domain_snapshot(env)
    assert {table for table in before if after[table] != before[table]} == {
        "retention_runs",
        "audit_events",
        "audit_heads",
    }
    row = state(env, values["id"])
    assert row.phase == 0 and row.anchors_removed == 0


@pytest.mark.parametrize("commit", [False, True])
def test_cleanup_deadlines_reset_on_commit_and_rollback(pg_engine, commit):
    settings = text(
        "SELECT current_setting('statement_timeout'), current_setting('lock_timeout'), "
        "current_setting('transaction_timeout')"
    )
    with pg_engine.connect() as connection:
        original = tuple(connection.execute(settings).one())
        connection.rollback()
        with Session(bind=connection) as session:
            purge.set_cleanup_timeouts(session)
            assert tuple(session.execute(settings).one()) == ("3s", "1s", "10s")
            if commit:
                session.commit()
            else:
                session.rollback()
        assert tuple(connection.execute(settings).one()) == original
