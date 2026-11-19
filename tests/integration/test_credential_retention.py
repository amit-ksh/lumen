"""Verify credential minimization through authenticated HTTP and PostgreSQL."""

from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.retention import recovery
from mediguard_api.retention.models import CredentialRetentionRun
from mediguard_api.sensors.models import SensorCredential, SensorHeartbeat
from mediguard_api.sources.models import SourceCompletion, SourceSession
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.sensor_support import bearer, heartbeat_body
from tests.integration.test_ingestion import body, send
from tests.integration.test_session_retention import policy
from tests.integration.test_source_completion import complete
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres
PREVIEW = "/api/v1/retention-credentials"
RUNS = "/api/v1/retention-credential-runs"
HEARTBEAT = "/api/v1/sensor/heartbeat"


def approve(env, headers, *, version=1, operation=None):
    intent = {"policy_version": version, "operation_id": str(operation or uuid4())}
    return env.auth.client.post(RUNS, headers=headers, json=intent)


def add_revoked(auth, sensor_id, count, *, foreign=False):
    clock = auth.clock()
    scope = auth.foreign_scope if foreign else auth.scope
    actor = auth.ids["foreign" if foreign else "admin"]
    identifiers = [uuid4() for _ in range(count)]
    with transaction(auth.engine) as session:
        session.add_all(
            SensorCredential(
                tenant_id=scope.tenant_id,
                sensor_id=sensor_id,
                id=identifier,
                key_id=identifier.hex * 2,
                token_hash=identifier.hex * 2,
                created_at=clock - timedelta(days=3),
                revoked_at=clock - timedelta(days=2),
                created_by_user_id=actor,
                revoked_by_user_id=actor,
                revocation_reason="Reviewed synthetic credential revocation",
            )
            for identifier in identifiers
        )
    return identifiers


def test_erased_proof_preserves_every_machine_lineage_and_idempotent_read(sensor_env):
    env = sensor_env
    auth = env.auth
    heartbeat = heartbeat_body(reported_capture_state="running")
    admitted = auth.client.post(HEARTBEAT, headers=bearer(env), json=heartbeat)
    assert admitted.status_code == 200
    source = register(env).json()["source"]
    ingest = body(source)
    batch = send(env, ingest)
    assert batch.status_code == 200
    key = uuid4()
    completion = complete(env, source, key)
    assert completion.status_code == 200
    with transaction(auth.engine) as session:
        historical_id = session.scalar(select(SensorCredential.id))
    rotation = auth.client.post(
        f"/api/v1/sensors/{env.sensor['id']}/rotate-token",
        headers=mutation_headers(env.info),
        json={"version": 1, "rationale": "Reviewed rotation before credential proof cleanup"},
    )
    assert rotation.status_code == 200
    current = replace(env, token=rotation.json()["token"])
    auth.clock.now += timedelta(days=1, microseconds=-1)
    headers = mutation_headers(signin(auth))
    policy(auth, headers, completed_source_days=30, expired_session_days=2)
    enabled = policy(auth, headers, version=1, revoked_credential_days=1)
    assert (enabled["completed_source_days"], enabled["expired_session_days"]) == (30, 2)
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 0
    auth.clock.now += timedelta(microseconds=1)
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 1
    response = approve(env, headers, version=2)
    assert response.status_code == 200, response.text
    receipt = response.json()
    assert receipt["proofs_erased"] == 1 and receipt["policy_version"] == 2
    assert auth.client.get(RUNS + "/" + receipt["id"]).json() == receipt
    assert approve(env, headers, version=2, operation=receipt["id"]).json() == receipt
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 0

    revoked = auth.client.post(HEARTBEAT, headers=bearer(env), json=heartbeat)
    assert revoked.status_code == 401
    contact = auth.client.post(HEARTBEAT, headers=bearer(current), json=heartbeat)
    assert contact.status_code == 200 and contact.json()["outcome"] == "duplicate"
    assert contact.json()["received_at"] == admitted.json()["received_at"]
    assert send(current, ingest).json() == batch.json()
    assert complete(current, source, key).json() == completion.json()
    with transaction(auth.engine) as session:
        row = session.get(SensorCredential, historical_id)
        assert row is not None and row.revoked_at is not None
        assert row.token_hash is None and row.key_id is None
        assert str(row.proof_erasure_run_id) == receipt["id"]
        assert session.scalar(select(SensorHeartbeat.credential_id)) == historical_id
        assert session.scalar(select(SourceSession.created_credential_id)) == historical_id
        assert session.scalar(select(SourceCompletion.completed_credential_id)) == historical_id
        assert session.scalar(select(NetworkEvent.accepted_credential_id)) == historical_id
        assert verify_chain(session, auth.scope).valid
    with recovery.snapshot(auth.engine) as snapshot:
        record = recovery.capture_record(snapshot)
        coverage = recovery.check_record(record, snapshot)
        assert record.version == 4 and coverage.credential_erasure_count == 1


def test_policy_off_by_default_batch_bound_and_tenant_receipts(sensor_env):
    env = sensor_env
    auth = env.auth
    identifiers = add_revoked(auth, UUID(env.sensor["id"]), 101)
    foreign = mutation_headers(signin(auth, "foreign", tenant="lab-b"))
    segment = auth.client.post(
        "/api/v1/capture-segments",
        headers=foreign,
        json={
            "slug": "foreign-lab",
            "name": "Fictional foreign segment",
            "capture_scope": "Synthetic fixture metadata only",
        },
    )
    assert segment.status_code == 201
    foreign_sensor = auth.client.post(
        "/api/v1/sensors",
        headers=foreign,
        json={
            "slug": "foreign-sensor",
            "name": "Fictional foreign sensor",
            "capture_segment_id": segment.json()["id"],
            "capture_mode": "fixture",
        },
    )
    assert foreign_sensor.status_code == 201
    (foreign_id,) = add_revoked(auth, UUID(foreign_sensor.json()["sensor"]["id"]), 1, foreign=True)
    current_admin = signin(auth)
    preview = auth.client.get(PREVIEW)
    assert preview.status_code == 200
    assert preview.json()["cutoff_at"] is None and preview.json()["eligible_in_next_batch"] == 0
    headers = mutation_headers(current_admin)
    policy(auth, headers, completed_source_days=20)
    disabled = approve(env, headers)
    assert disabled.status_code == 409 and disabled.json()["error"]["code"] == "retention_disabled"
    policy(auth, headers, 1, revoked_credential_days=1)
    stale = approve(env, headers)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "version_conflict"
    assert auth.client.get(PREVIEW).json()["more_eligible"] is True
    response = approve(env, headers, version=2)
    assert response.status_code == 200 and response.json()["proofs_erased"] == 100
    assert auth.client.get(PREVIEW).json()["eligible_in_next_batch"] == 1
    with transaction(auth.engine) as session:
        retained = session.scalars(
            select(SensorCredential).where(SensorCredential.id.in_(identifiers))
        ).all()
        assert len(retained) == 101
        assert sum(row.token_hash is None and row.key_id is None for row in retained) == 100
        current = session.scalar(
            select(SensorCredential).where(
                SensorCredential.tenant_id == auth.scope.tenant_id,
                SensorCredential.revoked_at.is_(None),
            )
        )
        assert current is not None and current.key_id is not None and current.token_hash is not None
        active_id = current.id
        other = session.get(SensorCredential, foreign_id)
        assert other is not None and other.proof_erasure_run_id is None
        assert other.token_hash is not None and other.key_id is not None
    receipt_id = UUID(response.json()["id"])
    with pytest.raises(IntegrityError):
        with auth.engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE sensor_credentials SET token_hash = NULL, key_id = NULL, "
                    "proof_erasure_run_id = :receipt_id WHERE id = :active_id"
                ),
                {"receipt_id": receipt_id, "active_id": active_id},
            )
    lookup = RUNS + "/" + str(receipt_id)
    for role in ("analyst", "viewer"):
        denied = approve(env, mutation_headers(signin(auth, role)), version=2)
        assert denied.status_code == 403 and auth.client.get(PREVIEW).status_code == 403
    signin(auth, "foreign", tenant="lab-b")
    assert auth.client.get(lookup).status_code == 404
    assert auth.client.get(PREVIEW).json()["cutoff_at"] is None


@pytest.mark.parametrize("failure", ["audit_insert", "commit"])
def test_erasure_and_receipt_roll_back_on_write_failure(sensor_env, failure):
    env = sensor_env
    headers = mutation_headers(env.info)
    identifiers = add_revoked(env.auth, UUID(env.sensor["id"]), 1)
    policy(env.auth, headers, revoked_credential_days=1)
    with env.auth.engine.begin() as connection:
        if failure == "audit_insert":
            connection.execute(
                text(
                    "ALTER TABLE audit_events ADD CONSTRAINT reject_test_erasure "
                    "CHECK (action <> 'retention.credential_proofs_erased')"
                )
            )
        else:
            connection.execute(text("CREATE TABLE test_proof_cleanup_commit (id uuid PRIMARY KEY)"))
            connection.execute(
                text(
                    "ALTER TABLE credential_retention_runs ADD CONSTRAINT reject_test_erasure "
                    "FOREIGN KEY (id) REFERENCES test_proof_cleanup_commit (id) "
                    "DEFERRABLE INITIALLY DEFERRED"
                )
            )
    operation = uuid4()
    rejected = approve(env, headers, operation=operation)
    assert rejected.status_code == 409
    assert env.auth.client.get(f"{RUNS}/{operation}").status_code == 404
    with transaction(env.auth.engine) as session:
        row = session.get(SensorCredential, identifiers[0])
        assert row is not None and row.token_hash is not None and row.key_id is not None
        assert row.proof_erasure_run_id is None
        assert session.scalar(select(CredentialRetentionRun.id)) is None
        assert verify_chain(session, env.auth.scope).valid


def test_credential_schema_preserves_prior_rows_and_refuses_to_discard_history(sensor_env):
    env = sensor_env
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0023_browser_session_retention")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    heartbeat = env.auth.client.post(HEARTBEAT, headers=bearer(env), json=heartbeat_body())
    assert heartbeat.status_code == 200
    with pytest.raises(IntegrityError):
        with env.auth.engine.begin() as connection:
            connection.execute(text("UPDATE sensor_credentials SET token_hash = NULL"))
    policy(env.auth, mutation_headers(env.info), revoked_credential_days=1)
    with pytest.raises(RuntimeError, match="Sensor credential retention history"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0023_browser_session_retention")
    with env.auth.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
