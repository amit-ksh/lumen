"""Preserve authenticated contact and historical visibility across diagnostic erasure."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.detection.__main__ import run_batch
from mediguard_api.detection.gap_models import SensorGapEpisode
from mediguard_api.retention import recovery
from mediguard_api.retention.models import HeartbeatRetentionRun
from mediguard_api.sensors.models import SensorHeartbeat
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_sensor_gaps import drain, heartbeat
from tests.integration.test_session_retention import policy

pytestmark = pytest.mark.postgres
PREVIEW = "/api/v1/retention-heartbeats"
RUNS = "/api/v1/retention-heartbeat-runs"
PREVIOUS = "0024_credential_retention"
DIAGNOSTICS = {
    "forwarder_version": "1.0",
    "zeek_version": "8.0",
    "reported_capture_state": "running",
    "capture_drops": 1,
    "pending_records": 2,
}


def approve(env, headers, version, operation=None):
    return env.auth.client.post(
        RUNS,
        headers=headers,
        json={"policy_version": version, "operation_id": str(operation or uuid4())},
    )


def submit(env):
    key = uuid4()
    reply = heartbeat(env, key, **DIAGNOSTICS)
    assert reply.status_code == 200
    return key, reply.json()["received_at"]


def test_cleanup_preserves_latest_pinned_and_replayed_contact(sensor_env):
    env = sensor_env
    auth = env.auth
    initial = auth.clock.now
    first, original_at = submit(env)
    auth.clock.now += timedelta(seconds=20)
    submit(env)
    auth.clock.now += timedelta(seconds=20)
    submit(env)
    auth.clock.now += timedelta(seconds=200)
    submit(env)
    auth.clock.now += timedelta(seconds=20)
    submit(env)
    drain(env)

    headers = mutation_headers(env.info)
    before = policy(auth, headers, completed_source_days=30, expired_session_days=3)
    enabled = policy(auth, headers, version=1, heartbeat_diagnostics_days=1)
    for field in ("completed_source_days", "expired_session_days", "revoked_credential_days"):
        assert enabled[field] == before[field]
    auth.clock.now = initial + timedelta(days=1, microseconds=-1)
    headers = mutation_headers(signin(auth))
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 0
    auth.clock.now += timedelta(microseconds=1)
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 1
    auth.clock.now += timedelta(minutes=10)
    preview = auth.client.get(PREVIEW).json()
    assert preview["eligible_in_next_batch"] == 2 and not preview["more_eligible"]

    rotation = auth.client.post(
        f"/api/v1/sensors/{env.sensor['id']}/rotate-token",
        headers=headers,
        json={"version": 1, "rationale": "Reviewed synthetic rotation before heartbeat cleanup"},
    )
    assert rotation.status_code == 200
    newer = replace(env, token=rotation.json()["token"])
    operation = uuid4()
    response = approve(env, headers, 2, operation)
    assert response.status_code == 200 and response.json()["diagnostics_erased"] == 2
    assert approve(env, headers, 2, operation).json() == response.json()
    assert auth.client.get(f"{RUNS}/{operation}").json() == response.json()
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 0
    assert heartbeat(env, first, **DIAGNOSTICS).status_code == 401
    replay = heartbeat(newer, first, **DIAGNOSTICS)
    assert replay.status_code == 200
    assert (replay.json()["outcome"], replay.json()["received_at"]) == ("duplicate", original_at)
    assert heartbeat(newer, first, **{**DIAGNOSTICS, "pending_records": 3}).status_code == 409
    assert (
        auth.client.get(f"/api/v1/sensors/{env.sensor['id']}").json()["reported_diagnostics"]
        == DIAGNOSTICS
    )

    with transaction(auth.engine) as session:
        rows = session.scalars(
            select(SensorHeartbeat)
            .where(SensorHeartbeat.tenant_id == auth.scope.tenant_id)
            .order_by(SensorHeartbeat.sequence)
        ).all()
        assert len(rows) == 5
        for row in rows[:2]:
            assert row.diagnostic_erasure_run_id == operation
            assert all(getattr(row, field) is None for field in DIAGNOSTICS)
        for row in rows[2:]:
            assert row.diagnostic_erasure_run_id is None
            assert all(getattr(row, field) == value for field, value in DIAGNOSTICS.items())
        episode = session.scalar(select(SensorGapEpisode))
        assert episode is not None
        assert (episode.basis_heartbeat_id, episode.recovery_heartbeat_id) == (
            rows[2].id,
            rows[3].id,
        )
        assert rows[0].heartbeat_id == first and rows[0].request_hash
        assert verify_chain(session, auth.scope).valid

    with recovery.snapshot(auth.engine) as snapshot:
        record = recovery.capture_record(snapshot)
        assert record.version == 9
        assert recovery.check_record(record, snapshot).heartbeat_erasure_count == 2
    with pytest.raises(RuntimeError, match="Heartbeat diagnostic retention history"):
        with auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)

    signin(auth, "foreign", tenant="lab-b")
    assert auth.client.get(f"{RUNS}/{operation}").status_code == 404
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 0
    analyst = mutation_headers(signin(auth, "analyst"))
    assert auth.client.get(PREVIEW).status_code == 403
    assert approve(env, analyst, 2).status_code == 403
    assert auth.client.get(f"{RUNS}/{operation}").status_code == 403


def test_unfinished_jobs_and_disabled_or_stale_policy_do_not_erase(sensor_env):
    env = sensor_env
    auth = env.auth
    submit(env)
    drain(env)
    auth.clock.now += timedelta(seconds=20)
    submit(env)
    auth.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(auth))
    result = auth.client.get(PREVIEW).json()
    assert result["policy_version"] == 0 and result["cutoff_at"] is None
    policy(auth, headers, completed_source_days=30)
    assert approve(env, headers, 1).json()["error"]["code"] == "retention_disabled"
    policy(auth, headers, version=1, heartbeat_diagnostics_days=1)
    assert approve(env, headers, 1).json()["error"]["code"] == "version_conflict"
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 0
    drain(env)
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 1


def test_simultaneous_approval_has_one_receipt_and_one_audit_entry(sensor_env):
    env = sensor_env
    auth = env.auth
    submit(env)
    auth.clock.now += timedelta(seconds=20)
    submit(env)
    drain(env)
    auth.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(auth))
    policy(auth, headers, heartbeat_diagnostics_days=1)
    operation = uuid4()
    ready = Barrier(2)

    def send():
        ready.wait(timeout=5)
        return approve(env, headers, 1, operation)

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(send) for _ in range(2)]
        first, second = (request.result(timeout=10) for request in pending)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json() and first.json()["diagnostics_erased"] == 1
    with transaction(auth.engine) as session:
        marked = session.scalars(
            select(SensorHeartbeat.id).where(
                SensorHeartbeat.tenant_id == auth.scope.tenant_id,
                SensorHeartbeat.diagnostic_erasure_run_id == operation,
            )
        ).all()
        approved = session.scalars(
            select(AuditEvent.id).where(
                AuditEvent.tenant_id == auth.scope.tenant_id,
                AuditEvent.resource_id == operation,
                AuditEvent.action == "retention.heartbeat_diagnostics_erased",
            )
        ).all()
        assert len(marked) == len(approved) == 1
        assert verify_chain(session, auth.scope).valid


def test_cleanup_is_bounded_in_a_tenant(sensor_env):
    env = sensor_env
    auth = env.auth
    for _ in range(102):
        submit(env)
        auth.clock.now += timedelta(seconds=10)
    assert run_batch(auth.engine, auth.clock, max_jobs=250).failed == 0

    auth.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(auth))
    policy(auth, headers, heartbeat_diagnostics_days=1)
    preview = auth.client.get(PREVIEW).json()
    assert preview["eligible_in_next_batch"] == 100 and preview["more_eligible"]
    first = approve(env, headers, 1)
    assert first.status_code == 200 and first.json()["diagnostics_erased"] == 100
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 1
    second = approve(env, headers, 1)
    assert second.status_code == 200 and second.json()["diagnostics_erased"] == 1
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 0
    assert (
        auth.client.get(f"/api/v1/sensors/{env.sensor['id']}").json()["reported_diagnostics"]
        == DIAGNOSTICS
    )


@pytest.mark.parametrize("failure", ["audit", "commit"])
def test_erasure_rolls_back_with_approval_and_audit(sensor_env, failure):
    env = sensor_env
    auth = env.auth
    witness, _ = submit(env)
    auth.clock.now += timedelta(seconds=10)
    submit(env)
    drain(env)
    auth.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(auth))
    policy(auth, headers, heartbeat_diagnostics_days=1)
    with auth.engine.begin() as connection:
        if failure == "audit":
            connection.exec_driver_sql(
                "ALTER TABLE audit_events ADD CONSTRAINT reject_test_heartbeat_approval "
                "CHECK (action <> 'retention.heartbeat_diagnostics_erased')"
            )
        else:
            connection.exec_driver_sql("CREATE TABLE test_heartbeat_commit (id uuid PRIMARY KEY)")
            connection.exec_driver_sql(
                "ALTER TABLE heartbeat_retention_runs ADD CONSTRAINT reject_test_heartbeat_erasure "
                "FOREIGN KEY (id) REFERENCES test_heartbeat_commit (id) "
                "DEFERRABLE INITIALLY DEFERRED"
            )
    operation = uuid4()
    assert approve(env, headers, 1, operation).status_code == 409
    assert auth.client.get(f"{RUNS}/{operation}").status_code == 404
    with transaction(auth.engine) as session:
        row = session.scalar(
            select(SensorHeartbeat).where(
                SensorHeartbeat.tenant_id == auth.scope.tenant_id,
                SensorHeartbeat.heartbeat_id == witness,
            )
        )
        assert row is not None and row.diagnostic_erasure_run_id is None
        assert row.reported_capture_state == "running"
        assert session.get(HeartbeatRetentionRun, (auth.scope.tenant_id, operation)) is None
        assert verify_chain(session, auth.scope).valid


def test_prior_migration_preserves_rows_and_guard_rejects_unmarked_changes(sensor_env):
    env = sensor_env
    auth = env.auth
    key, _ = submit(env)
    policy(auth, mutation_headers(env.info), completed_source_days=20)
    statement = text(
        "SELECT (to_jsonb(sensor_heartbeats) - 'diagnostic_erasure_run_id')::text "
        "FROM sensor_heartbeats WHERE heartbeat_id=:key"
    )
    with auth.engine.begin() as connection:
        before = connection.scalar(statement, {"key": key})
        assert before
        command.downgrade(migration_config(connection), PREVIOUS)
        assert connection.scalar(statement, {"key": key}) == before
        command.upgrade(migration_config(connection), "head")
        assert connection.scalar(statement, {"key": key}) == before
        command.check(migration_config(connection))
        assert not connection.scalar(
            text(
                "SELECT EXISTS (SELECT 1 FROM retention_policy_revisions "
                "WHERE heartbeat_diagnostics_days IS NOT NULL)"
            )
        )
    with pytest.raises(IntegrityError):
        with auth.engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE sensor_heartbeats SET reported_capture_state=NULL "
                    "WHERE heartbeat_id=:key"
                ),
                {"key": key},
            )
