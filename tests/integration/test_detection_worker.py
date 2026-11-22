from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Barrier
from threading import Event as ThreadEvent
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import verify_chain
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline
from mediguard_api.db import transaction
from mediguard_api.detection import worker
from mediguard_api.detection.__main__ import run_batch
from mediguard_api.detection.models import (
    AlertMatch,
    IncidentAlert,
    NetworkAlert,
    NetworkIncident,
    RuleDefinition,
    RuleEvaluation,
    RuleTask,
)
from mediguard_api.detection.worker import Lease, LeaseLost, claim, run_one
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import EvaluationJob
from sqlalchemy import delete, event, func, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from tests.conftest import migration_config, revision_step
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_ingestion import body, send, source_time
from tests.integration.test_source_completion import complete as finish_source
from tests.integration.test_source_sessions import register
from tests.integration.window_support import legacy_input

pytestmark = pytest.mark.postgres


def drain(env):
    results = []
    for _ in range(20):
        result = run_one(env.auth.engine, env.auth.scope, env.auth.clock)
        if result == "idle":
            return results
        results.append(result)
    raise AssertionError("worker failed to reach an idle supported queue")


def counts(session):
    return tuple(
        session.scalar(select(func.count()).select_from(model))
        for model in (RuleEvaluation, NetworkAlert, AlertMatch, NetworkIncident, IncidentAlert)
    )


def test_matches_are_atomic_idempotent_and_complete_all_network_rules(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    configuration(env, source)
    payload = body(source)
    assert send(env, payload).status_code == 200
    assert sorted(drain(env)) == ["dispatched", "evaluated", "evaluated", "evaluated"]
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 2, 2, 1, 2)
        results = session.scalars(select(RuleEvaluation)).all()
        assert {item.rule_id: item.outcome for item in results} == {
            "NET-001": "matched",
            "NET-002": "matched",
            "NET-003": "not_applicable",
        }
        assert (
            session.scalar(
                select(func.count()).select_from(RuleTask).where(RuleTask.state == "pending")
            )
            == 0
        )
        assert set(session.scalars(select(RuleTask.state))) == {"done"}
        assert session.scalar(select(EvaluationJob.state)) == "dispatched"
        assert verify_chain(session, env.auth.scope).valid
    env.auth.clock.now += timedelta(seconds=2)
    assert send(env, payload).status_code == 200
    assert send(env, body(source)).json()["duplicate_count"] == 1
    assert drain(env) == []
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 2, 2, 1, 2)


@pytest.mark.parametrize("baseline", ["missing", "expired", "retired", "not_yet_effective"])
def test_inactive_policy_is_a_recorded_configuration_gap(sensor_env, baseline):
    env = sensor_env
    source = register(env).json()["source"]
    configuration(env, source, baseline=baseline)
    assert send(env, body(source)).status_code == 200
    assert drain(env) == ["dispatched", "evaluated", "evaluated", "evaluated"]
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 0, 0, 0, 0)
        assert set(session.scalars(select(RuleEvaluation.reason))) == {"baseline_not_active"}


@pytest.mark.parametrize("identity", ["unknown", "ambiguous"])
def test_unresolved_identity_cannot_create_network_alerts(sensor_env, identity):
    env = sensor_env
    source = register(env).json()["source"]
    if identity == "ambiguous":
        configuration(env, source, count=2)
    assert send(env, body(source)).status_code == 200
    assert drain(env) == ["dispatched", "evaluated", "evaluated", "evaluated"]
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 0, 0, 0, 0)
        assert set(session.scalars(select(RuleEvaluation.reason))) == {"identity_unresolved"}


def prepare(env):
    source = register(env).json()["source"]
    devices, _ = configuration(env, source)
    assert send(env, body(source)).status_code == 200
    return source, devices[0]


def lease_for(env, queue="dispatch", now=None):
    if queue == "rule":
        # These tests exercise baseline consequence/audit failure, even when
        # the independent temporal task is also ready.
        with transaction(env.auth.engine) as session:
            session.execute(
                update(RuleTask)
                .where(
                    RuleTask.tenant_id == env.auth.scope.tenant_id,
                    RuleTask.state == "pending",
                    RuleTask.rule_id.in_(("NET-001", "NET-002")),
                )
                .values(available_at=(now or env.auth.clock()) - timedelta(seconds=1))
            )
    lease = claim(env.auth.engine, env.auth.scope, queue, now or env.auth.clock())
    assert isinstance(lease, Lease)
    return lease


def publish(env, device, at, *, peers=(), services=()):
    with transaction(env.auth.engine) as session:
        publish_baseline(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            device,
            UUID(env.segment["id"]),
            BaselinePublish(
                expected_version=1,
                peers=[{"address": address} for address in peers],
                services=list(services),
                rationale="Explicit synthetic regression baseline approval",
            ),
            at,
            uuid4(),
        )


@pytest.mark.parametrize(
    "peers,services,expected",
    [
        (["198.51.100.20"], [{"transport": "tcp", "port": 443}], set()),
        ([], [{"transport": "tcp", "port": 443}], {"NET-001"}),
        (["198.51.100.20"], [{"transport": "udp", "port": 443}], {"NET-002"}),
        (
            ["198.51.100.21"],
            [{"peer_address": "198.51.100.21", "transport": "tcp", "port": 443}],
            {"NET-001", "NET-002"},
        ),
    ],
)
def test_exact_original_policy_near_misses_and_independent_predicates(
    sensor_env, peers, services, expected
):
    env = sensor_env
    source = register(env).json()["source"]
    devices, _ = configuration(env, source)
    publish(
        env, devices[0], source_time(source) - timedelta(seconds=1), peers=peers, services=services
    )
    assert send(env, body(source)).status_code == 200
    drain(env)
    with transaction(env.auth.engine) as session:
        assert set(session.scalars(select(NetworkAlert.rule_id))) == expected
        assert session.scalar(select(func.count()).select_from(RuleEvaluation)) == 3


def test_later_policy_does_not_reinterpret_stored_event(sensor_env):
    env = sensor_env
    _, device = prepare(env)
    publish(
        env,
        device,
        env.auth.clock(),
        peers=["198.51.100.20"],
        services=[{"transport": "tcp", "port": 443}],
    )
    drain(env)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 2, 2, 1, 2)


def test_completion_dispatch_waits_for_real_net003_evaluation(sensor_env):
    env = sensor_env
    source, _ = prepare(env)
    assert finish_source(env, source).status_code == 200
    assert sorted(drain(env)) == [
        "dispatched",
        "dispatched",
        "evaluated",
        "evaluated",
        "evaluated",
        "evaluated",
    ]
    with transaction(env.auth.engine) as session:
        assert set(session.scalars(select(RuleTask.state))) == {"done"}
        assert (
            session.scalar(
                select(func.count())
                .select_from(RuleEvaluation)
                .where(RuleEvaluation.rule_id == "NET-003")
            )
            == 1
        )
        assert set(session.scalars(select(EvaluationJob.state))) == {"dispatched"}


def test_new_evidence_groups_and_preserves_human_resolution(sensor_env):
    env = sensor_env
    prepare(env)
    drain(env)
    with transaction(env.auth.engine) as session:
        incident = session.scalar(select(NetworkIncident))
        incident.status, incident.version = "resolved", 7
        incident.resolved_at = env.auth.clock()
        incident.resolution_reason = "Synthetic human investigation completed"
        incident.assigned_user_id = env.auth.ids["analyst"]
        human = (
            incident.id,
            incident.status,
            incident.version,
            incident.resolved_at,
            incident.resolution_reason,
            incident.assigned_user_id,
        )
    source = register(env, simulation_run_id=str(uuid4())).json()["source"]
    assert send(env, body(source)).status_code == 200
    drain(env)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (6, 2, 4, 1, 2)
        assert set(session.scalars(select(NetworkAlert.match_count))) == {2}
        incident = session.scalar(select(NetworkIncident))
        assert (
            incident.id,
            incident.status,
            incident.version,
            incident.resolved_at,
            incident.resolution_reason,
            incident.assigned_user_id,
        ) == human
        assert verify_chain(session, env.auth.scope).valid


@pytest.mark.parametrize("queue", ["dispatch", "rule"])
def test_expired_claim_is_recovered_and_stale_worker_is_fenced(sensor_env, queue):
    env = sensor_env
    prepare(env)
    if queue == "rule":
        assert run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "dispatched"
    old = lease_for(env, queue)
    env.auth.clock.now += timedelta(seconds=30)
    new = lease_for(env, queue)
    assert new.id == old.id and new.token != old.token
    with pytest.raises(LeaseLost):
        worker.complete(env.auth.engine, old, env.auth.clock)
    assert worker.fail(env.auth.engine, old, env.auth.clock()) == "lease_lost"
    assert worker.complete(env.auth.engine, new, env.auth.clock)
    drain(env)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 2, 2, 1, 2)


def test_expiry_during_consequences_rolls_back_everything(sensor_env):
    env = sensor_env
    prepare(env)
    assert run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "dispatched"
    lease = lease_for(env, "rule")
    readings = iter([env.auth.clock(), env.auth.clock() + timedelta(seconds=30)])
    with pytest.raises(LeaseLost):
        worker.complete(env.auth.engine, lease, lambda: next(readings))
    with transaction(env.auth.engine) as session:
        assert counts(session) == (0, 0, 0, 0, 0)
        assert not session.scalars(
            select(AuditEvent).where(AuditEvent.action.like("alert.%"))
        ).all()
    env.auth.clock.now += timedelta(seconds=30)
    drain(env)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 2, 2, 1, 2)


@pytest.mark.parametrize("fault", ["audit", "commit"])
def test_audit_or_commit_failure_keeps_claim_and_zero_partial_consequences(
    sensor_env, monkeypatch, fault
):
    env = sensor_env
    prepare(env)
    assert run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "dispatched"
    lease = lease_for(env, "rule")

    def fail(*args, **kwargs):
        raise SQLAlchemyError("synthetic rollback injection")

    if fault == "audit":
        with monkeypatch.context() as patch:
            patch.setattr(worker, "append_audit", fail)
            with pytest.raises(SQLAlchemyError):
                worker.complete(env.auth.engine, lease, env.auth.clock)
    else:
        event.listen(Session, "before_commit", fail)
        try:
            with pytest.raises(SQLAlchemyError):
                worker.complete(env.auth.engine, lease, env.auth.clock)
        finally:
            event.remove(Session, "before_commit", fail)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (0, 0, 0, 0, 0)
        assert session.scalar(select(RuleTask.state).where(RuleTask.id == lease.id)) == "leased"
    assert worker.complete(env.auth.engine, lease, env.auth.clock)
    drain(env)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 2, 2, 1, 2)


def test_worker_tenant_fence_and_cross_tenant_task_rejection(sensor_env):
    env = sensor_env
    prepare(env)
    foreign = env.auth.foreign_scope
    assert run_one(env.auth.engine, foreign, env.auth.clock) == "idle"
    lease = lease_for(env)
    with pytest.raises(LeaseLost):
        worker.complete(env.auth.engine, replace(lease, scope=foreign), env.auth.clock)
    assert worker.complete(env.auth.engine, lease, env.auth.clock)
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                update(RuleTask)
                .where(RuleTask.tenant_id == env.auth.scope.tenant_id)
                .values(tenant_id=foreign.tenant_id)
            )
    drain(env)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 2, 2, 1, 2)


def test_concurrent_claimers_take_distinct_jobs_and_evaluators_group_once(sensor_env):
    env = sensor_env
    source, _ = prepare(env)
    assert finish_source(env, source).status_code == 200
    with ThreadPoolExecutor(max_workers=2) as pool:
        leases = list(pool.map(lambda _: lease_for(env), range(2)))
    assert len({item.id for item in leases}) == 2
    for lease in leases:
        worker.complete(env.auth.engine, lease, env.auth.clock)
    with ThreadPoolExecutor(max_workers=2) as pool:
        leases = list(pool.map(lambda _: lease_for(env, "rule"), range(2)))
    assert len({item.id for item in leases}) == 2
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert all(
            pool.map(lambda lease: worker.complete(env.auth.engine, lease, env.auth.clock), leases)
        )
    assert drain(env) == ["evaluated", "evaluated"]
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 2, 2, 1, 2)
        assert verify_chain(session, env.auth.scope).valid


@pytest.mark.parametrize("rule_id", ["NET-001", "NET-002", "NET-003"])
def test_frozen_catalog_failure_retries_with_bounded_safe_diagnostics(sensor_env, rule_id):
    env = sensor_env
    prepare(env)
    with transaction(env.auth.engine) as session:
        session.execute(
            update(RuleDefinition).where(RuleDefinition.rule_id == rule_id).values(spec_json="{}")
        )
    assert run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "retry_scheduled"
    assert drain(env) == []
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(RuleTask)) == 0
        job = session.scalar(select(EvaluationJob))
        assert job.error_code == "evaluation_failed" and job.attempts == 1
        assert job.available_at == env.auth.clock() + timedelta(seconds=2)
        session.execute(update(EvaluationJob).where(EvaluationJob.id == job.id).values(attempts=9))
    env.auth.clock.now += timedelta(seconds=2)
    assert run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "failed"
    with transaction(env.auth.engine) as session:
        job = session.scalar(select(EvaluationJob))
        assert job.attempts == 10 and job.state == "failed" and job.lease_token is None
        assert counts(session) == (0, 0, 0, 0, 0)


def test_exhausted_expired_claim_is_visible_and_does_not_hide_next_work(sensor_env):
    env = sensor_env
    source, _ = prepare(env)
    assert finish_source(env, source).status_code == 200
    lease = lease_for(env)
    with transaction(env.auth.engine) as session:
        session.execute(
            update(EvaluationJob).where(EvaluationJob.id == lease.id).values(attempts=10)
        )
    env.auth.clock.now += timedelta(seconds=30)
    assert run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "attempts_exhausted"
    assert run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "dispatched"


def test_cli_batch_bounds_pagination_and_partial_coverage(sensor_env):
    env = sensor_env
    prepare(env)
    first = run_batch(env.auth.engine, env.auth.clock, max_jobs=1)
    assert first.actions == 1 and first.status == "budget_reached"
    assert first.supported_outstanding == 3 and first.unsupported_pending == 0
    second = run_batch(env.auth.engine, env.auth.clock)
    assert second.status == "idle_supported" and second.actions == 3
    assert second.supported_outstanding == 0 and second.unsupported_pending == 0
    empty = run_batch(env.auth.engine, env.auth.clock, after=UUID(int=2**128 - 1))
    assert empty.tenants == 0 and empty.actions == 0 and empty.next_after is None
    page = run_batch(env.auth.engine, env.auth.clock, max_tenants=1)
    assert page.tenants == 1 and page.next_after is not None
    last = run_batch(env.auth.engine, env.auth.clock, max_tenants=1, after=page.next_after)
    assert last.tenants == 1 and last.next_after is None
    assert page.unsupported_pending + last.unsupported_pending == 0


def test_prior_migration_preserves_pending_jobs_and_backfills_schedule(sensor_env, monkeypatch):
    env = sensor_env
    with legacy_input(env, monkeypatch):
        source, _ = prepare(env)
        assert finish_source(env, source).status_code == 200
    with transaction(env.auth.engine) as session:
        original = [
            (row.id, row.created_at, row.event_id, row.completion_id)
            for row in session.scalars(select(EvaluationJob).order_by(EvaluationJob.id))
        ]
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0010_source_completion")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    with transaction(env.auth.engine) as session:
        rows = session.scalars(select(EvaluationJob).order_by(EvaluationJob.id)).all()
        assert [
            (row.id, row.created_at, row.event_id, row.completion_id) for row in rows
        ] == original
        assert all(
            row.state == "pending" and row.attempts == 0 and row.available_at == row.created_at
            for row in rows
        )
    assert len(drain(env)) == 6
    with pytest.raises(RuntimeError, match="window admission/evaluation history"):
        with env.auth.engine.begin() as connection:
            revision_step(connection, "0012_failure_windows", "downgrade")


def test_same_tenant_wrong_event_parent_is_rejected_by_database(sensor_env):
    env = sensor_env
    prepare(env)
    source = register(env, simulation_run_id=str(uuid4())).json()["source"]
    assert send(env, body(source)).status_code == 200
    drain(env)
    with transaction(env.auth.engine) as session:
        task = session.scalar(
            select(RuleTask).where(RuleTask.source_session_id == UUID(source["id"]))
        )
        other_parent = session.scalar(
            select(EvaluationJob.id).where(EvaluationJob.source_session_id != UUID(source["id"]))
        )
        task_id = task.id
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.execute(
                update(RuleTask)
                .where(RuleTask.tenant_id == env.auth.scope.tenant_id, RuleTask.id == task_id)
                .values(parent_job_id=other_parent)
            )


def test_nonmatched_evaluation_cannot_be_linked_as_alert_evidence(sensor_env):
    env = sensor_env
    source, device = prepare(env)
    drain(env)
    publish(
        env,
        device,
        source_time(source) - timedelta(seconds=1),
        peers=["198.51.100.20"],
        services=[{"transport": "tcp", "port": 443}],
    )
    another = register(env, simulation_run_id=str(uuid4())).json()["source"]
    ack = send(env, body(another)).json()
    event_id = UUID(ack["results"][0]["event_id"])
    drain(env)
    with transaction(env.auth.engine) as session:
        evaluation = session.scalar(
            select(RuleEvaluation).where(
                RuleEvaluation.event_id == event_id, RuleEvaluation.rule_id == "NET-001"
            )
        )
        assert evaluation.outcome == "not_matched"
        alert_id = session.scalar(select(NetworkAlert.id).where(NetworkAlert.rule_id == "NET-001"))
        evaluation_id = evaluation.id
    with pytest.raises(IntegrityError):
        with transaction(env.auth.engine) as session:
            session.add(
                AlertMatch(
                    tenant_id=env.auth.scope.tenant_id,
                    alert_id=alert_id,
                    evaluation_id=evaluation_id,
                    device_id=device,
                    rule_id="NET-001",
                    rule_version=1,
                    evaluation_outcome="matched",
                )
            )


def test_empty_worker_poll_uses_one_transaction_without_changing_any_queue(sensor_env):
    env = sensor_env
    begins = []

    def started(connection):
        begins.append(1)
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")

    event.listen(env.auth.engine, "begin", started)
    try:
        assert run_one(env.auth.engine, env.auth.foreign_scope, env.auth.clock) == "idle"
    finally:
        event.remove(env.auth.engine, "begin", started)
    assert len(begins) == 1, "An empty poll must not open one transaction per queue"


def test_rotated_queue_scan_commits_its_fenced_claim_before_consequences(sensor_env, monkeypatch):
    env = sensor_env
    prepare(env)
    original = worker.complete
    visible = []

    def complete_after_claim(engine, lease, clock):
        with transaction(engine) as session:
            model = worker.queue_model(lease.queue)
            row = session.scalar(
                select(model).where(model.tenant_id == lease.scope.tenant_id, model.id == lease.id)
            )
            assert row is not None and row.state == "leased" and row.lease_token == lease.token
            visible.append(lease.queue)
        return original(engine, lease, clock)

    monkeypatch.setattr(worker, "complete", complete_after_claim)
    assert run_one(env.auth.engine, env.auth.scope, env.auth.clock, queue_offset=2) == "dispatched"
    assert visible == ["dispatch"]
    assert sorted(drain(env)) == ["evaluated", "evaluated", "evaluated"]
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid


def test_active_claim_is_one_statement_and_commits_current_opaque_fence(sensor_env):
    env = sensor_env
    prepare(env)
    statements = []

    def executed(connection, cursor, statement, parameters, context, executemany):
        if "evaluation_jobs" in statement:
            statements.append(1)

    event.listen(env.auth.engine, "before_cursor_execute", executed)
    try:
        lease = claim(env.auth.engine, env.auth.scope, "dispatch", env.auth.clock())
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", executed)
    assert isinstance(lease, Lease)
    assert len(statements) == 1, "A current fenced claim must use one queue statement"
    with transaction(env.auth.engine) as session:
        row = session.scalar(
            select(EvaluationJob).where(
                EvaluationJob.tenant_id == env.auth.scope.tenant_id, EvaluationJob.id == lease.id
            )
        )
        assert row.state == "leased" and row.attempts == 1 and row.lease_token == lease.token
    assert worker.complete(env.auth.engine, lease, env.auth.clock)


def test_independent_nonmatching_evaluations_can_hold_the_tenant_head_concurrently(
    sensor_env, monkeypatch
):
    env = sensor_env
    source = register(env).json()["source"]
    devices, _ = configuration(env, source)
    publish(
        env,
        devices[0],
        source_time(source) - timedelta(seconds=1),
        peers=["198.51.100.20"],
        services=[{"transport": "tcp", "port": 443}],
    )
    assert send(env, body(source)).status_code == 200
    assert run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "dispatched"
    leases = {}
    for _ in range(3):
        lease = claim(env.auth.engine, env.auth.scope, "rule", env.auth.clock())
        assert isinstance(lease, Lease)
        with transaction(env.auth.engine) as session:
            rule = session.scalar(
                select(RuleTask.rule_id).where(
                    RuleTask.tenant_id == env.auth.scope.tenant_id, RuleTask.id == lease.id
                )
            )
        leases[rule] = lease
    entered = Barrier(2)
    evaluate = worker.evaluate_task

    def concurrently(session, scope, task, now, **options):
        if task.rule_id in {"NET-001", "NET-002"}:
            entered.wait(timeout=2)
        return evaluate(session, scope, task, now, **options)

    monkeypatch.setattr(worker, "evaluate_task", concurrently)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [
            pool.submit(worker.complete, env.auth.engine, leases[rule], env.auth.clock)
            for rule in ("NET-001", "NET-002")
        ]
        assert all(result.result(timeout=5) for result in pending)
    assert worker.complete(env.auth.engine, leases["NET-003"], env.auth.clock)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 0, 0, 0, 0)
        assert verify_chain(session, env.auth.scope).valid


def test_misleading_shared_hint_rolls_back_positive_evaluation(sensor_env, monkeypatch):
    env = sensor_env
    prepare(env)
    assert run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "dispatched"
    lease = lease_for(env, "rule")
    with transaction(env.auth.engine) as session:
        before_audit = list(session.scalars(select(AuditEvent.id).order_by(AuditEvent.id)))
    with monkeypatch.context() as patch:
        patch.setattr(worker, "_exclusive_scope", lambda *args: False)
        with pytest.raises(ValueError, match="^evaluation_requires_exclusive_scope$"):
            worker.complete(env.auth.engine, lease, env.auth.clock)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (0, 0, 0, 0, 0)
        assert list(session.scalars(select(AuditEvent.id).order_by(AuditEvent.id))) == before_audit
        task = session.scalar(
            select(RuleTask).where(
                RuleTask.tenant_id == env.auth.scope.tenant_id, RuleTask.id == lease.id
            )
        )
        assert task.state == "leased" and task.lease_token == lease.token
        assert verify_chain(session, env.auth.scope).valid
    assert worker.complete(env.auth.engine, lease, env.auth.clock)
    drain(env)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 2, 2, 1, 2)
        assert verify_chain(session, env.auth.scope).valid


def test_shared_dispatch_still_requires_present_tenant_head(sensor_env):
    env = sensor_env
    prepare(env)
    lease = lease_for(env)
    with transaction(env.auth.engine) as session:
        session.execute(delete(AuditHead).where(AuditHead.tenant_id == env.auth.scope.tenant_id))
    with pytest.raises(ApiError) as caught:
        worker.complete(env.auth.engine, lease, env.auth.clock)
    assert caught.value.status == 503
    with transaction(env.auth.engine) as session:
        assert counts(session) == (0, 0, 0, 0, 0)
        assert session.scalar(select(func.count()).select_from(RuleTask)) == 0
        job = session.scalar(
            select(EvaluationJob).where(
                EvaluationJob.tenant_id == env.auth.scope.tenant_id, EvaluationJob.id == lease.id
            )
        )
        assert job.state == "leased" and job.lease_token == lease.token


def test_dispatch_reads_rule_catalog_and_existing_tasks_once(sensor_env):
    env = sensor_env
    prepare(env)
    lease = lease_for(env)
    reads = []

    def count_dispatch_reads(connection, cursor, statement, parameters, context, executemany):
        sql = statement.lower().lstrip()
        if sql.startswith("select") and (
            "from rule_definitions" in sql or "from rule_tasks" in sql
        ):
            reads.append(statement)

    event.listen(env.auth.engine, "before_cursor_execute", count_dispatch_reads)
    try:
        assert worker.complete(env.auth.engine, lease, env.auth.clock)
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", count_dispatch_reads)
    assert len(reads) == 2
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(RuleTask)) == 3
    drain(env)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 2, 2, 1, 2)
        assert verify_chain(session, env.auth.scope).valid


def test_independent_worker_allows_audited_admission_but_protects_head_key(sensor_env, monkeypatch):
    env = sensor_env
    source = register(env).json()["source"]
    devices, _ = configuration(env, source)
    publish(
        env,
        devices[0],
        source_time(source) - timedelta(seconds=1),
        peers=["198.51.100.20"],
        services=[{"transport": "tcp", "port": 443}],
    )
    assert send(env, body(source)).status_code == 200
    assert run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "dispatched"
    lease = lease_for(env, "rule")
    entered, release = ThreadEvent(), ThreadEvent()
    evaluate = worker.evaluate_task

    def hold_independent(session, scope, task, now, **options):
        entered.set()
        assert release.wait(timeout=15)
        return evaluate(session, scope, task, now, **options)

    monkeypatch.setattr(worker, "evaluate_task", hold_independent)
    with ThreadPoolExecutor(max_workers=1) as pool:
        finishing = pool.submit(worker.complete, env.auth.engine, lease, env.auth.clock)
        try:
            assert entered.wait(timeout=3)
            response = send(env, body(source))
            with pytest.raises(DBAPIError) as blocked:
                with transaction(env.auth.engine) as session:
                    session.execute(text("SET LOCAL lock_timeout = '200ms'"))
                    session.execute(
                        delete(AuditHead).where(AuditHead.tenant_id == env.auth.scope.tenant_id)
                    )
            assert blocked.value.orig.sqlstate == "55P03"
        finally:
            release.set()
        assert finishing.result(timeout=10)
    assert response.status_code == 200
    assert response.json()["duplicate_count"] == 1
    drain(env)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 0, 0, 0, 0)
        assert verify_chain(session, env.auth.scope).valid


def test_wrong_key_only_hint_cannot_enter_temporal_handler(sensor_env, monkeypatch):
    env = sensor_env
    prepare(env)
    assert run_one(env.auth.engine, env.auth.scope, env.auth.clock) == "dispatched"
    with transaction(env.auth.engine) as session:
        session.execute(
            update(RuleTask)
            .where(
                RuleTask.tenant_id == env.auth.scope.tenant_id,
                RuleTask.rule_id == "NET-003",
            )
            .values(available_at=env.auth.clock() - timedelta(seconds=1))
        )
    lease = claim(env.auth.engine, env.auth.scope, "rule", env.auth.clock())
    assert isinstance(lease, Lease)
    with transaction(env.auth.engine) as session:
        assert (
            session.scalar(
                select(RuleTask.rule_id).where(
                    RuleTask.tenant_id == env.auth.scope.tenant_id, RuleTask.id == lease.id
                )
            )
            == "NET-003"
        )

    def unexpected_temporal(*args, **kwargs):
        raise AssertionError("key-only execution entered a temporal handler")

    with monkeypatch.context() as patch:
        patch.setattr(worker, "_exclusive_scope", lambda *args: False)
        patch.setattr(worker.windows, "event_task", unexpected_temporal)
        with pytest.raises(ValueError, match="^evaluation_requires_exclusive_scope$"):
            worker.complete(env.auth.engine, lease, env.auth.clock)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (0, 0, 0, 0, 0)
        task = session.scalar(
            select(RuleTask).where(
                RuleTask.tenant_id == env.auth.scope.tenant_id, RuleTask.id == lease.id
            )
        )
        assert task.state == "leased" and task.lease_token == lease.token
    assert worker.complete(env.auth.engine, lease, env.auth.clock)
    drain(env)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (3, 2, 2, 1, 2)
        assert verify_chain(session, env.auth.scope).valid
