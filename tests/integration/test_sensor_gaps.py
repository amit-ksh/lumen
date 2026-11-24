from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest
from alembic import command
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.detection import sensor_gaps, worker
from mediguard_api.detection.gap_models import (
    HeartbeatGapJob,
    SensorGapAlert,
    SensorGapEpisode,
    SensorGapIncident,
    SensorGapTimer,
    SensorVisibilityClock,
)
from mediguard_api.sensors.models import Sensor, SensorHeartbeat
from sqlalchemy import delete, event, func, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from tests.conftest import migration_config, revision_step
from tests.integration.sensor_support import bearer, heartbeat_body

pytestmark = pytest.mark.postgres


def heartbeat(env, key=None, **extra):
    return env.auth.client.post(
        "/api/v1/sensor/heartbeat",
        headers=bearer(env),
        json=heartbeat_body(heartbeat_id=str(key or uuid4()), **extra),
    )


def drain(env):
    leases = []
    for _ in range(100):
        lease = worker.claim(
            env.auth.engine, env.auth.scope, "sensor_heartbeat", env.auth.clock()
        ) or worker.claim(env.auth.engine, env.auth.scope, "sensor_timer", env.auth.clock())
        if lease is None:
            return leases
        assert isinstance(lease, worker.Lease)
        worker.complete(env.auth.engine, lease, env.auth.clock)
        leases.append(lease)
    raise AssertionError("sensor work did not drain")


def counts(session):
    return tuple(
        session.scalar(select(func.count()).select_from(model))
        for model in (SensorGapEpisode, SensorGapAlert, SensorGapIncident)
    )


def test_never_seen_grace_exact_threshold_open_and_recovery(sensor_env):
    env = sensor_env
    assert drain(env) == []
    env.auth.clock.now += timedelta(seconds=180)
    assert drain(env) == []
    env.auth.clock.now += timedelta(microseconds=1)
    assert len(drain(env)) == 1
    with transaction(env.auth.engine) as session:
        assert counts(session) == (1, 1, 1)
        gap = session.scalar(select(SensorGapEpisode))
        assert (
            gap.basis_sequence == 0
            and gap.reason == "never_seen_overdue"
            and gap.recovery_at is None
        )
        assert gap.started_at == env.auth.clock()
        alert = session.scalar(select(SensorGapAlert))
        assert (
            alert.severity,
            alert.evidence_confidence,
            alert.identity_confidence,
            alert.time_basis,
        ) == ("low", "high", "unknown", "server_time")
        incident = session.scalar(select(SensorGapIncident))
        incident.status, incident.version = "under_review", 7
        incident.assigned_user_id = env.auth.ids["analyst"]
    assert drain(env) == []
    env.auth.clock.now += timedelta(seconds=20)
    received = heartbeat(env)
    assert received.status_code == 200, received.text
    assert len(drain(env)) == 1
    with transaction(env.auth.engine) as session:
        gap = session.scalar(select(SensorGapEpisode))
        assert gap.recovery_sequence == 1 and gap.recovery_at == env.auth.clock()
        incident = session.scalar(select(SensorGapIncident))
        assert (
            incident.status == "under_review"
            and incident.version == 7
            and incident.assigned_user_id == env.auth.ids["analyst"]
        )
        assert counts(session) == (1, 1, 1) and verify_chain(session, env.auth.scope).valid


def test_duplicate_heartbeat_never_creates_or_refreshes_signal_work(sensor_env):
    env = sensor_env
    key = uuid4()
    first = heartbeat(env, key)
    assert first.status_code == 200
    assert len(drain(env)) == 1
    env.auth.clock.now += timedelta(seconds=181)
    duplicate = heartbeat(env, key)
    assert duplicate.status_code == 200 and duplicate.json()["outcome"] == "duplicate"
    assert duplicate.json()["received_at"] == first.json()["received_at"]
    assert len(drain(env)) == 1
    with transaction(env.auth.engine) as session:
        assert counts(session) == (1, 1, 1)
        assert session.scalar(select(func.count()).select_from(HeartbeatGapJob)) == 1
        assert session.scalar(select(Sensor.heartbeat_sequence)) == 1
        assert session.scalar(select(SensorGapEpisode.recovery_at)) is None


def test_worker_downtime_and_reordered_receipts_preserve_whole_historical_intervals(sensor_env):
    env = sensor_env
    env.auth.clock.now += timedelta(seconds=200)
    assert heartbeat(env).status_code == 200
    env.auth.clock.now += timedelta(seconds=200)
    assert heartbeat(env).status_code == 200
    env.auth.clock.now += timedelta(seconds=200)
    lease = worker.claim(env.auth.engine, env.auth.scope, "sensor_timer", env.auth.clock())
    assert isinstance(lease, worker.Lease)
    worker.complete(env.auth.engine, lease, env.auth.clock)
    with transaction(env.auth.engine) as session:
        session.execute(
            update(HeartbeatGapJob)
            .where(HeartbeatGapJob.sequence == 2)
            .values(available_at=env.auth.clock() - timedelta(days=1))
        )
    assert len(drain(env)) == 2
    with transaction(env.auth.engine) as session:
        gaps = session.scalars(
            select(SensorGapEpisode).order_by(SensorGapEpisode.basis_sequence)
        ).all()
        assert [item.basis_sequence for item in gaps] == [0, 1, 2]
        assert [item.recovery_sequence for item in gaps] == [1, 2, None]
        assert (
            gaps[0].recovery_at < gaps[0].detected_at and gaps[1].recovery_at < gaps[1].detected_at
        )
        assert counts(session) == (3, 3, 3) and verify_chain(session, env.auth.scope).valid


@pytest.mark.parametrize("seen", [False, True])
def test_timer_after_unevaluated_recovery_closes_previous_episode_before_opening_next(
    sensor_env, seen
):
    env = sensor_env
    if seen:
        assert heartbeat(env).status_code == 200
        drain(env)
    env.auth.clock.now += timedelta(seconds=181)
    assert len(drain(env)) == 1
    assert heartbeat(env).status_code == 200
    # The recovery receipt is durable but its evaluator has not run. A timer
    # worker may be selected first following another missed interval.
    env.auth.clock.now += timedelta(seconds=181)
    lease = worker.claim(env.auth.engine, env.auth.scope, "sensor_timer", env.auth.clock())
    assert isinstance(lease, worker.Lease)
    worker.complete(env.auth.engine, lease, env.auth.clock)
    assert len(drain(env)) == 1
    with transaction(env.auth.engine) as session:
        gaps = session.scalars(
            select(SensorGapEpisode).order_by(SensorGapEpisode.basis_sequence)
        ).all()
        assert [gap.recovery_sequence for gap in gaps] == [2 if seen else 1, None]
        assert counts(session) == (2, 2, 2) and verify_chain(session, env.auth.scope).valid


@pytest.mark.parametrize("age_us,expected", [(179_999_999, 0), (180_000_000, 0), (180_000_001, 1)])
@pytest.mark.parametrize("seen", [False, True])
def test_receipt_interval_microsecond_boundaries(sensor_env, age_us, expected, seen):
    env = sensor_env
    if seen:
        assert heartbeat(env).status_code == 200
        drain(env)
    env.auth.clock.now += timedelta(microseconds=age_us)
    assert heartbeat(env).status_code == 200
    drain(env)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (expected,) * 3
        assert verify_chain(session, env.auth.scope).valid
        if expected:
            assert session.scalar(select(SensorGapEpisode.recovery_at)) == env.auth.clock()


def test_heartbeat_fences_claimed_timer_and_recovery_is_still_evaluated(sensor_env):
    env = sensor_env
    env.auth.clock.now += timedelta(seconds=181)
    lease = worker.claim(env.auth.engine, env.auth.scope, "sensor_timer", env.auth.clock())
    assert isinstance(lease, worker.Lease)
    assert heartbeat(env).status_code == 200
    with pytest.raises(worker.LeaseLost):
        worker.complete(env.auth.engine, lease, env.auth.clock)
    assert worker.fail(env.auth.engine, lease, env.auth.clock()) == "lease_lost"
    assert len(drain(env)) == 1
    with transaction(env.auth.engine) as session:
        timer = session.get(SensorGapTimer, lease.id)
        assert timer.state == "superseded" and timer.lease_token is None
        assert timer.superseding_sequence == 1 and timer.finished_at == env.auth.clock()
        assert counts(session) == (1, 1, 1)
        assert session.scalar(select(SensorGapEpisode.recovery_sequence)) == 1


@pytest.mark.parametrize("queue", ["sensor_timer", "sensor_heartbeat"])
def test_expired_sensor_lease_and_foreign_tenant_are_fenced(sensor_env, queue):
    env = sensor_env
    env.auth.clock.now += timedelta(seconds=181)
    if queue == "sensor_heartbeat":
        assert heartbeat(env).status_code == 200
    old = worker.claim(env.auth.engine, env.auth.scope, queue, env.auth.clock())
    assert isinstance(old, worker.Lease)
    with pytest.raises(worker.LeaseLost):
        worker.complete(env.auth.engine, replace(old, scope=env.auth.foreign_scope), env.auth.clock)
    env.auth.clock.now += timedelta(seconds=30)
    new = worker.claim(env.auth.engine, env.auth.scope, queue, env.auth.clock())
    assert isinstance(new, worker.Lease) and new.id == old.id and new.token != old.token
    with pytest.raises(worker.LeaseLost):
        worker.complete(env.auth.engine, old, env.auth.clock)
    assert worker.complete(env.auth.engine, new, env.auth.clock)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (1, 1, 1) and verify_chain(session, env.auth.scope).valid


@pytest.mark.parametrize("queue", ["sensor_timer", "sensor_heartbeat"])
@pytest.mark.parametrize("fault", ["audit", "commit", "expiry"])
def test_sensor_consequences_audit_clock_and_ack_are_atomic(sensor_env, monkeypatch, queue, fault):
    env = sensor_env
    env.auth.clock.now += timedelta(seconds=181)
    if queue == "sensor_heartbeat":
        assert heartbeat(env).status_code == 200
    lease = worker.claim(env.auth.engine, env.auth.scope, queue, env.auth.clock())
    assert isinstance(lease, worker.Lease)

    def fail(*args, **kwargs):
        raise SQLAlchemyError("synthetic rollback injection")

    if fault == "audit":
        with monkeypatch.context() as patch:
            patch.setattr(sensor_gaps, "append_audit", fail)
            with pytest.raises(SQLAlchemyError):
                worker.complete(env.auth.engine, lease, env.auth.clock)
    elif fault == "commit":
        event.listen(Session, "before_commit", fail)
        try:
            with pytest.raises(SQLAlchemyError):
                worker.complete(env.auth.engine, lease, env.auth.clock)
        finally:
            event.remove(Session, "before_commit", fail)
    else:
        times = iter([env.auth.clock(), env.auth.clock() + timedelta(seconds=30)])
        with pytest.raises(worker.LeaseLost):
            worker.complete(env.auth.engine, lease, lambda: next(times))
    with transaction(env.auth.engine) as session:
        assert counts(session) == (0, 0, 0)
        assert session.scalar(select(SensorVisibilityClock.evaluated_at)) is None
        assert session.get(worker.queue_model(queue), lease.id).state == "leased"
        assert verify_chain(session, env.auth.scope).valid
    assert worker.complete(env.auth.engine, lease, env.auth.clock)
    with transaction(env.auth.engine) as session:
        assert counts(session) == (1, 1, 1)


def test_worker_clock_high_water_rejects_new_contact_but_preserves_duplicate_receipt(sensor_env):
    env = sensor_env
    key = uuid4()
    first = heartbeat(env, key)
    assert first.status_code == 200
    drain(env)
    env.auth.clock.now += timedelta(seconds=181)
    drain(env)
    env.auth.clock.now -= timedelta(seconds=1)
    assert heartbeat(env).status_code == 503
    duplicate = heartbeat(env, key)
    assert (
        duplicate.status_code == 200
        and duplicate.json()["received_at"] == first.json()["received_at"]
    )
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(Sensor.heartbeat_sequence)) == 1
        assert session.scalar(select(func.count()).select_from(SensorHeartbeat)) == 1
        assert counts(session) == (1, 1, 1)
    env.auth.clock.now += timedelta(seconds=2)
    assert heartbeat(env).status_code == 200
    drain(env)
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(SensorGapEpisode.recovery_sequence)) == 2


@pytest.mark.parametrize("missing", [SensorVisibilityClock, SensorGapTimer])
def test_missing_schedule_rolls_back_receipt_and_registry_mutation(sensor_env, missing):
    env = sensor_env
    with transaction(env.auth.engine) as session:
        session.execute(delete(missing))
        before = verify_chain(session, env.auth.scope).checked_count
    result = heartbeat(env)
    assert (
        result.status_code == 503
        and result.json()["error"]["code"] == "sensor_schedule_unavailable"
    )
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(Sensor.heartbeat_sequence)) == 0
        assert session.scalar(select(func.count()).select_from(SensorHeartbeat)) == 0
        assert session.scalar(select(func.count()).select_from(HeartbeatGapJob)) == 0
        assert verify_chain(session, env.auth.scope).checked_count == before


@pytest.mark.parametrize("field", ["heartbeat_id", "sequence", "at", "tenant_id", "sensor_id"])
def test_job_receipt_fact_binding_rejects_forged_or_foreign_reference(sensor_env, field):
    env = sensor_env
    assert heartbeat(env).status_code == 200
    values = {
        "heartbeat_id": uuid4(),
        "sequence": 2,
        "at": env.auth.clock() + timedelta(microseconds=1),
        "tenant_id": env.auth.foreign_scope.tenant_id,
        "sensor_id": uuid4(),
    }
    change = {field: values[field]}
    if field == "sequence":
        change["basis_sequence"] = 1
    with pytest.raises(IntegrityError), transaction(env.auth.engine) as session:
        session.execute(update(HeartbeatGapJob).values(**change))
    assert len(drain(env)) == 1


def test_recovery_and_superseding_sequence_cannot_bypass_composite_fks_with_null(sensor_env):
    env = sensor_env
    env.auth.clock.now += timedelta(seconds=181)
    assert heartbeat(env).status_code == 200
    drain(env)
    with pytest.raises(IntegrityError), transaction(env.auth.engine) as session:
        session.execute(update(SensorGapEpisode).values(recovery_sequence=None))
    with pytest.raises(IntegrityError), transaction(env.auth.engine) as session:
        session.execute(
            update(SensorGapTimer)
            .where(SensorGapTimer.state == "superseded")
            .values(superseding_sequence=None)
        )


def test_two_workers_claim_one_timer_and_create_one_episode(sensor_env):
    env = sensor_env
    env.auth.clock.now += timedelta(seconds=181)
    with ThreadPoolExecutor(max_workers=2) as pool:
        leases = list(
            pool.map(
                lambda _: worker.claim(
                    env.auth.engine, env.auth.scope, "sensor_timer", env.auth.clock()
                ),
                range(2),
            )
        )
    claimed = [lease for lease in leases if isinstance(lease, worker.Lease)]
    assert len(claimed) == 1 and leases.count(None) == 1
    worker.complete(env.auth.engine, claimed[0], env.auth.clock)
    assert drain(env) == []
    with transaction(env.auth.engine) as session:
        assert counts(session) == (1, 1, 1) and verify_chain(session, env.auth.scope).valid


def test_migration_backfills_original_receipts_and_current_timer_without_changing_history(
    sensor_env, monkeypatch
):
    env = sensor_env
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0012_failure_windows")
    with monkeypatch.context() as patch:
        patch.setattr("mediguard_api.sensors.service.schedule_heartbeat", lambda *args: None)
        # The tenant lifecycle column was added after this schema revision.
        patch.setattr("mediguard_api.sensors.service.require_active", lambda *args: None)
        env.auth.clock.now += timedelta(seconds=181)
        assert heartbeat(env).status_code == 200
        env.auth.clock.now += timedelta(seconds=181)
        assert heartbeat(env).status_code == 200
    with transaction(env.auth.engine) as session:
        receipts = [
            (h.id, h.sequence, h.received_at, h.previous_received_at)
            for h in session.scalars(select(SensorHeartbeat).order_by(SensorHeartbeat.sequence))
        ]
        before = verify_chain(session, env.auth.scope)
    with env.auth.engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    with transaction(env.auth.engine) as session:
        assert [
            (h.id, h.sequence, h.received_at, h.previous_received_at)
            for h in session.scalars(select(SensorHeartbeat).order_by(SensorHeartbeat.sequence))
        ] == receipts
        assert verify_chain(session, env.auth.scope) == before
        jobs = session.scalars(select(HeartbeatGapJob).order_by(HeartbeatGapJob.sequence)).all()
        assert [(j.heartbeat_id, j.sequence, j.at) for j in jobs] == [r[:3] for r in receipts]
        assert all(j.provenance == "legacy_backfill" for j in jobs)
        timer = session.scalar(select(SensorGapTimer))
        assert timer.basis_sequence == 2 and timer.basis_heartbeat_id == receipts[-1][0]
    assert len(drain(env)) == 2
    with transaction(env.auth.engine) as session:
        assert counts(session) == (2, 2, 2) and verify_chain(session, env.auth.scope).valid
    with (
        pytest.raises(RuntimeError, match="visibility evaluation history"),
        env.auth.engine.begin() as connection,
    ):
        revision_step(connection, "0013_sensor_gaps", "downgrade")


def test_bounded_batch_continues_unvisited_tenants_and_future_timers_are_not_backlog(sensor_env):
    from mediguard_api.detection.__main__ import run_batch

    from tests.integration.test_source_sessions import another_sensor

    env = sensor_env
    another_sensor(env, foreign=True)
    before = run_batch(env.auth.engine, env.auth.clock)
    assert (
        before.actions == 0 and before.supported_outstanding == 0 and before.scheduled_timers == 2
    )
    env.auth.clock.now += timedelta(seconds=181)
    first = run_batch(env.auth.engine, env.auth.clock, max_jobs=1)
    assert first.actions == 1 and first.next_after is not None
    second = run_batch(env.auth.engine, env.auth.clock, max_jobs=1, after=first.next_after)
    assert second.actions == 1 and second.next_after is None
    with transaction(env.auth.engine) as session:
        assert counts(session) == (2, 2, 2)
        assert set(session.scalars(select(SensorGapEpisode.tenant_id))) == {
            env.auth.scope.tenant_id,
            env.auth.foreign_scope.tenant_id,
        }


def test_queue_rotation_processes_heartbeat_and_timer_despite_pending_network_rules(sensor_env):
    from mediguard_api.detection.__main__ import run_batch
    from mediguard_api.detection.models import RuleTask

    from tests.integration.test_detection_worker import prepare

    env = sensor_env
    prepare(env)
    run_batch(env.auth.engine, env.auth.clock, max_jobs=1, queue_offset=1)
    env.auth.clock.now += timedelta(seconds=181)
    assert heartbeat(env).status_code == 200
    env.auth.clock.now += timedelta(seconds=181)
    assert run_batch(env.auth.engine, env.auth.clock, max_jobs=1, queue_offset=2).actions == 1
    assert run_batch(env.auth.engine, env.auth.clock, max_jobs=1, queue_offset=3).actions == 1
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(HeartbeatGapJob.state)) == "done"
        assert (
            session.scalar(select(SensorGapTimer.state).where(SensorGapTimer.basis_sequence == 1))
            == "done"
        )
        assert set(session.scalars(select(RuleTask.state))) == {"pending"}
        assert counts(session) == (2, 2, 2)


def test_backward_worker_clock_does_not_ack_or_rewrite_high_water(sensor_env):
    env = sensor_env
    assert heartbeat(env).status_code == 200
    env.auth.clock.now += timedelta(seconds=1)
    assert heartbeat(env).status_code == 200
    env.auth.clock.now += timedelta(seconds=100)
    first = worker.claim(env.auth.engine, env.auth.scope, "sensor_heartbeat", env.auth.clock())
    assert isinstance(first, worker.Lease)
    worker.complete(env.auth.engine, first, env.auth.clock)
    high_water = env.auth.clock()
    env.auth.clock.now -= timedelta(seconds=1)
    second = worker.claim(env.auth.engine, env.auth.scope, "sensor_heartbeat", env.auth.clock())
    assert isinstance(second, worker.Lease)
    with pytest.raises(ValueError, match="server_clock_uncertain"):
        worker.complete(env.auth.engine, second, env.auth.clock)
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(SensorVisibilityClock.evaluated_at)) == high_water
        assert session.get(HeartbeatGapJob, second.id).state == "leased"
        assert counts(session) == (0, 0, 0)
    env.auth.clock.now = high_water
    worker.complete(env.auth.engine, second, env.auth.clock)


@pytest.mark.parametrize("queue", ["sensor_heartbeat", "sensor_timer"])
def test_exhausted_sensor_attempts_are_reported_and_do_not_erase_history(sensor_env, queue):
    from mediguard_api.detection.__main__ import run_batch

    env = sensor_env
    env.auth.clock.now += timedelta(seconds=181)
    if queue == "sensor_heartbeat":
        assert heartbeat(env).status_code == 200
    lease = worker.claim(env.auth.engine, env.auth.scope, queue, env.auth.clock())
    assert isinstance(lease, worker.Lease)
    model = worker.queue_model(queue)
    with transaction(env.auth.engine) as session:
        session.execute(update(model).where(model.id == lease.id).values(attempts=10))
    env.auth.clock.now += timedelta(seconds=30)
    assert (
        worker.claim(env.auth.engine, env.auth.scope, queue, env.auth.clock())
        == "attempts_exhausted"
    )
    result = run_batch(env.auth.engine, env.auth.clock)
    assert result.status == "attention_required" and result.failed == 1
    with transaction(env.auth.engine) as session:
        row = session.get(model, lease.id)
        assert row.state == "failed" and row.error_code == "lease_attempts_exhausted"
        assert row.finished_at is None and row.lease_token is None


def test_resolved_incident_survives_receipt_recovery_and_a_later_episode(sensor_env):
    env = sensor_env
    env.auth.clock.now += timedelta(seconds=181)
    drain(env)
    with transaction(env.auth.engine) as session:
        incident = session.scalar(select(SensorGapIncident))
        old_id = incident.id
        incident.status, incident.version = "resolved", 9
        incident.resolved_at = env.auth.clock()
        incident.resolution_reason = "Synthetic investigation completed by analyst"
        incident.assigned_user_id = env.auth.ids["analyst"]
    assert heartbeat(env).status_code == 200
    drain(env)
    env.auth.clock.now += timedelta(seconds=181)
    drain(env)
    with transaction(env.auth.engine) as session:
        original = session.get(SensorGapIncident, old_id)
        assert original.status == "resolved" and original.version == 9
        assert original.resolution_reason == "Synthetic investigation completed by analyst"
        assert original.assigned_user_id == env.auth.ids["analyst"]
        assert (
            session.scalar(select(SensorGapIncident).where(SensorGapIncident.id != old_id)).status
            == "open"
        )
        assert counts(session) == (2, 2, 2)


def test_migration_rejects_inconsistent_first_receipt_before_changing_schema(
    sensor_env, monkeypatch
):
    from sqlalchemy import inspect, text

    env = sensor_env
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0012_failure_windows")
    with monkeypatch.context() as patch:
        patch.setattr("mediguard_api.sensors.service.schedule_heartbeat", lambda *args: None)
        # The tenant lifecycle column was added after this schema revision.
        patch.setattr("mediguard_api.sensors.service.require_active", lambda *args: None)
        assert heartbeat(env).status_code == 200
    with transaction(env.auth.engine) as session:
        session.execute(update(SensorHeartbeat).values(previous_received_at=env.auth.clock()))
    with (
        pytest.raises(RuntimeError, match="requires explicit review"),
        env.auth.engine.begin() as connection,
    ):
        command.upgrade(migration_config(connection), "head")
    with env.auth.engine.connect() as connection:
        assert (
            connection.scalar(text("SELECT version_num FROM alembic_version"))
            == "0012_failure_windows"
        )
        assert "sensor_gap_timers" not in inspect(connection).get_table_names()
    with transaction(env.auth.engine) as session:
        session.execute(update(SensorHeartbeat).values(previous_received_at=None))
    with env.auth.engine.begin() as connection:
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))


def test_busy_batch_rechecks_idle_tenant_when_its_timer_becomes_due(sensor_env, monkeypatch):
    from mediguard_api.detection import __main__ as runner

    from tests.integration.test_failure_windows import prepare, records
    from tests.integration.test_ingestion import body, send
    from tests.integration.test_source_sessions import another_sensor

    env = sensor_env
    foreign = env.auth.foreign_scope
    another_sensor(env, foreign=True)
    source = prepare(env)
    assert send(env, body(source, records=records("failures"))).status_code == 200

    scheduler_time = 0.0
    start = env.auth.clock()
    foreign_polls = []
    real_run_one = runner.run_one

    def observe(engine, scope, clock, **options):
        nonlocal scheduler_time
        if scope == foreign:
            foreign_polls.append(scheduler_time)
        else:
            scheduler_time += 0.25
            if foreign_polls and scheduler_time >= foreign_polls[0] + 0.75:
                env.auth.clock.now = start + timedelta(seconds=181)
        return real_run_one(engine, scope, clock, **options)

    monkeypatch.setattr(runner, "run_one", observe)
    monkeypatch.setattr(runner, "monotonic", lambda: scheduler_time)
    result = runner.run_batch(env.auth.engine, env.auth.clock, max_jobs=16)
    assert result.actions == 16 and result.failed == 0
    assert len(foreign_polls) >= 2
    assert 1 <= foreign_polls[1] - foreign_polls[0] <= 1.25
    with transaction(env.auth.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(SensorGapEpisode)
                .where(SensorGapEpisode.tenant_id == foreign.tenant_id)
            )
            == 1
        )
