"""WORM audit anchoring, local lab (F9; ADR-0055).

Synthetic data only. The object-lock bucket is modeled by `FakeLockedBucket`; the same lock
behavior is exercised against a real MinIO in `test_minio_object_lock`, which is skipped unless
MEDIGUARD_TEST_MINIO_ENDPOINT, MEDIGUARD_TEST_MINIO_ACCESS_KEY and MEDIGUARD_TEST_MINIO_SECRET_KEY
are set (the recorded run is in docs/c019).
"""

import base64
import os
from datetime import timedelta
from uuid import uuid4

import pytest
from alembic import command
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from mediguard_api.anchoring.cli import report, run_anchor, run_verify
from mediguard_api.anchoring.models import AuditAnchor
from mediguard_api.anchoring.service import (
    AnchorRefused,
    AnchorSigner,
    anchor_tenant,
    object_key,
    prefix_for,
    public_key_line,
    verify_against_database,
    verify_bucket,
)
from mediguard_api.anchoring.store import LockRefused, ObjectExists, S3AnchorStore
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import (
    ZERO_HASH,
    AuditActor,
    AuditMetadata,
    append_audit,
    hash_entry,
    verify_chain,
)
from mediguard_api.db import MIGRATION_HEAD, transaction
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DBAPIError

from tests.conftest import migration_config
from tests.integration.anchor_support import FakeLockedBucket
from tests.integration.auth_support import AuthEnvironment, signin
from tests.integration.sensor_support import SensorEnvironment, bearer, heartbeat_body

pytestmark = pytest.mark.postgres

DAYS = 1


def signer() -> AnchorSigner:
    return AnchorSigner(Ed25519PrivateKey.generate())


@pytest.fixture
def lab(auth_env: AuthEnvironment):
    bucket = FakeLockedBucket(auth_env.clock)
    return auth_env, bucket, signer()


def anchor(env: AuthEnvironment, bucket, key: AnchorSigner, scope=None):
    scope = scope or env.scope
    with transaction(env.engine) as session:
        return anchor_tenant(session, scope, bucket, key, now=env.clock(), retention_days=DAYS)


def keys_of(key: AnchorSigner) -> dict:
    return {key.key_id: key.public}


def append_event(env: AuthEnvironment, scope=None) -> None:
    with transaction(env.engine) as session:
        append_audit(
            session,
            scope or env.scope,
            actor=AuditActor(actor_type="system"),
            action="settings.updated",
            resource_type="tenant",
            resource_id=(scope or env.scope).tenant_id,
            request_id=uuid4(),
            metadata=AuditMetadata(reason_code="synthetic_test"),
        )


def head(env: AuthEnvironment, scope=None) -> tuple[int, str]:
    with transaction(env.engine) as session:
        row = session.get(AuditHead, (scope or env.scope).tenant_id)
        return row.last_sequence, row.last_hash


def verify(env, bucket, key, scope=None, *, database=True):
    scope = scope or env.scope
    result, anchors = verify_bucket(bucket, scope.tenant_id, keys_of(key))
    if database:
        with transaction(env.engine) as session:
            verify_against_database(session, scope, anchors, result)
    return result


def rewrite_consistently(env: AuthEnvironment, *, keep: int | None = None) -> None:
    """A privileged rewrite that leaves a valid local chain (the F9 threat)."""
    with transaction(env.engine) as session:
        events = list(
            session.scalars(
                select(AuditEvent)
                .where(AuditEvent.tenant_id == env.scope.tenant_id)
                .order_by(AuditEvent.sequence)
            )
        )
        if keep is not None:
            for dropped in events[keep:]:
                session.delete(dropped)
            events = events[:keep]
        previous = ZERO_HASH
        for event in events:
            if keep is None and event.sequence == 1:
                event.resource_id = uuid4()
            event.previous_hash = previous
            event.entry_hash = hash_entry(event)
            previous = event.entry_hash
        row = session.get(AuditHead, env.scope.tenant_id)
        row.last_sequence, row.last_hash = len(events), previous


# ---- anchoring and continuity ---------------------------------------------------------------


def test_anchor_signs_records_and_is_idempotent(lab) -> None:
    env, bucket, key = lab
    first = anchor(env, bucket, key)
    assert (first.status, first.anchor_index) == ("anchored", 1)
    again = anchor(env, bucket, key)
    assert (again.status, again.anchor_index) == ("unchanged", 1)
    assert len(bucket.objects) == 1
    append_event(env)
    second = anchor(env, bucket, key)
    assert (second.status, second.anchor_index) == ("anchored", 2)
    result = verify(env, bucket, key)
    assert result.ok and result.anchors_checked == 2 and result.db_checked
    with transaction(env.engine) as session:
        rows = list(session.scalars(select(AuditAnchor).order_by(AuditAnchor.anchor_index)))
    assert rows[1].previous_anchor_sha256 == rows[0].payload_sha256
    assert rows[0].retain_until == env.clock() + timedelta(days=DAYS)
    assert rows[0].signature_key_id == key.key_id


def test_anchor_refuses_an_invalid_chain_and_a_truncated_one(lab) -> None:
    env, bucket, key = lab
    with transaction(env.engine) as session:
        victim = session.scalar(
            select(AuditEvent).where(AuditEvent.tenant_id == env.scope.tenant_id).limit(1)
        )
        victim.entry_hash = "f" * 64
    with pytest.raises(AnchorRefused, match="chain_hash_mismatch"):
        anchor(env, bucket, key)
    assert not bucket.objects
    with transaction(env.engine) as session:
        assert session.scalar(select(AuditAnchor)) is None


def test_anchor_refuses_to_move_backwards(lab) -> None:
    env, bucket, key = lab
    anchor(env, bucket, key)
    rewrite_consistently(env, keep=2)
    with pytest.raises(AnchorRefused, match="chain_truncated_behind_anchor"):
        anchor(env, bucket, key)


def test_retry_after_a_lost_row_adopts_the_existing_object(lab) -> None:
    env, bucket, key = lab
    anchor(env, bucket, key)
    # Simulate the row never having been recorded: a fresh tenant-less attempt hits the key.
    body = next(iter(bucket.objects.values()))[0].body
    other = FakeLockedBucket(env.clock)
    other.put_once(object_key(env.scope.tenant_id, 1), body, env.clock() + timedelta(days=1))
    with transaction(env.engine) as session:
        session.connection().exec_driver_sql("ALTER TABLE audit_anchors DISABLE TRIGGER USER")
        session.execute(delete(AuditAnchor))
        session.connection().exec_driver_sql("ALTER TABLE audit_anchors ENABLE TRIGGER USER")
    result = anchor(env, other, key)
    assert result.status == "adopted" and result.anchor_index == 1
    # A different signed object at the key is a conflict, not an adoption.
    with transaction(env.engine) as session:
        session.connection().exec_driver_sql("ALTER TABLE audit_anchors DISABLE TRIGGER USER")
        session.execute(delete(AuditAnchor))
        session.connection().exec_driver_sql("ALTER TABLE audit_anchors ENABLE TRIGGER USER")
    append_event(env)
    with pytest.raises(AnchorRefused, match="anchor_object_conflict"):
        anchor(env, other, key)


# ---- detection ------------------------------------------------------------------------------


def test_a_consistently_rewritten_chain_is_detected_against_the_anchor(lab) -> None:
    env, bucket, key = lab
    anchor(env, bucket, key)
    assert verify(env, bucket, key).ok
    rewrite_consistently(env)
    with transaction(env.engine) as session:
        assert verify_chain(session, env.scope).valid  # local verification alone is fooled
    result = verify(env, bucket, key)
    assert not result.ok and "history_rewritten" in result.findings


def test_a_truncated_chain_is_detected(lab) -> None:
    env, bucket, key = lab
    anchor(env, bucket, key)
    rewrite_consistently(env, keep=2)
    result = verify(env, bucket, key)
    assert not result.ok and "chain_truncated" in result.findings


def test_signature_and_payload_tampering_are_detected(lab) -> None:
    env, bucket, key = lab
    anchor(env, bucket, key)
    stored = object_key(env.scope.tenant_id, 1)
    original = bucket.objects[stored][0].body
    swapped = original.replace(b'"last_sequence":', b'"last_sequence":9')
    bucket.tamper_original(stored, swapped)
    assert "anchor_signature_invalid" in verify(env, bucket, key).findings
    bucket.tamper_original(stored, original)
    assert verify(env, bucket, key).ok
    # A signature by an unknown key is refused, not trusted.
    result, _ = verify_bucket(bucket, env.scope.tenant_id, keys_of(signer()))
    assert "anchor_unknown_key" in result.findings
    bucket.tamper_original(stored, b"{not json")
    assert "anchor_malformed" in verify(env, bucket, key).findings


def test_missing_and_replaced_anchors_are_detected_from_the_bucket_alone(lab) -> None:
    env, bucket, key = lab
    anchor(env, bucket, key)
    append_event(env)
    anchor(env, bucket, key)
    append_event(env)
    anchor(env, bucket, key)
    tenant = env.scope.tenant_id
    bucket.remove_for_test(object_key(tenant, 2))
    result = verify(env, bucket, key, database=False)
    assert not result.ok and "anchor_missing" in result.findings and not result.db_checked
    # Dropping the newest anchor is only visible against the database record.
    bucket.remove_for_test(object_key(tenant, 3))
    full = verify(env, bucket, key)
    assert not full.ok and "anchor_missing" in full.findings


def test_a_replaced_middle_anchor_breaks_the_anchor_chain(lab) -> None:
    env, bucket, key = lab
    anchor(env, bucket, key)
    append_event(env)
    anchor(env, bucket, key)
    append_event(env)
    anchor(env, bucket, key)
    # An attacker who holds the signing key re-signs a different second anchor.
    with transaction(env.engine) as session:
        rows = list(session.scalars(select(AuditAnchor).order_by(AuditAnchor.anchor_index)))
    from mediguard_api.anchoring.service import build_envelope

    _, forged = build_envelope(
        key,
        tenant_id=env.scope.tenant_id,
        index=2,
        last_sequence=rows[1].last_sequence,
        last_hash="a" * 64,
        previous_sha256=rows[0].payload_sha256,
        anchored_at=env.clock(),
        retain_until=env.clock() + timedelta(days=1),
    )
    bucket.tamper_original(object_key(env.scope.tenant_id, 2), forged)
    result = verify(env, bucket, key, database=False)
    assert "anchor_chain_broken" in result.findings
    assert "anchor_row_mismatch" in verify(env, bucket, key).findings


def test_an_overwrite_attempt_is_reported_and_the_original_still_counts(lab) -> None:
    env, bucket, key = lab
    anchor(env, bucket, key)
    stored = object_key(env.scope.tenant_id, 1)
    with pytest.raises(ObjectExists):
        bucket.put_once(stored, b"{}", env.clock() + timedelta(days=1))
    bucket.privileged_overwrite(stored, b'{"payload":{},"signature":""}')
    result = verify(env, bucket, key)
    assert "anchor_overwrite_attempt" in result.findings
    assert not result.ok
    assert result.anchors_checked == 1  # the locked original verified


def test_bucket_alone_verification_needs_no_database(lab) -> None:
    env, bucket, key = lab
    anchor(env, bucket, key)
    append_event(env)
    anchor(env, bucket, key)
    env.engine.dispose()
    # Nothing below touches the database: signatures and continuity only.
    result, anchors = verify_bucket(bucket, env.scope.tenant_id, keys_of(key))
    assert result.ok and not result.db_checked and [a.index for a in anchors] == [1, 2]
    assert (
        run_verify(
            bucket,
            public_key_line(key.public),
            [(env.scope.tenant_id, "lab-a")],
            None,
        )
        == 0
    )
    bucket.remove_for_test(object_key(env.scope.tenant_id, 1))
    assert (
        run_verify(
            bucket,
            public_key_line(key.public),
            [(env.scope.tenant_id, "lab-a")],
            None,
        )
        == 2
    )


# ---- object lock ----------------------------------------------------------------------------


def exercise_lock(store, *, now) -> None:
    key = f"anchors/{uuid4()}/00000001.json"
    version = store.put_once(key, b'{"a":1}', now + timedelta(days=1))
    with pytest.raises(ObjectExists):
        store.put_once(key, b'{"a":2}', now + timedelta(days=1))
    with pytest.raises(LockRefused):
        store.delete_version(key, version)
    assert store.get(key, version) == b'{"a":1}'
    listed = [v for v in store.list_versions(key) if v.key == key]
    assert [v.version_id for v in listed] == [version]


def test_fake_object_lock_refuses_overwrite_and_delete(lab) -> None:
    env, bucket, _ = lab
    exercise_lock(bucket, now=env.clock())
    key = "anchors/x/00000001.json"
    version = bucket.put_once(key, b"{}", env.clock() + timedelta(hours=1))
    env.clock.now = env.clock() + timedelta(hours=2)
    bucket.delete_version(key, version)  # allowed only after retention ends


@pytest.mark.skipif(
    not os.environ.get("MEDIGUARD_TEST_MINIO_ENDPOINT"),
    reason="needs a running lab MinIO (docker compose profile lab-worm)",
)
def test_minio_object_lock() -> None:
    from datetime import UTC, datetime

    store = S3AnchorStore(
        os.environ["MEDIGUARD_TEST_MINIO_ENDPOINT"],
        "mg-test-anchors",
        os.environ["MEDIGUARD_TEST_MINIO_ACCESS_KEY"],
        os.environ["MEDIGUARD_TEST_MINIO_SECRET_KEY"],
    )
    store.ensure_bucket(1)
    exercise_lock(store, now=datetime.now(UTC))


# ---- API, tenants, outage, schema -----------------------------------------------------------


def test_anchor_status_and_cross_tenant_reads(lab) -> None:
    env, bucket, key = lab
    signin(env)
    anchor(env, bucket, key)
    anchor(env, bucket, key, env.foreign_scope)
    body = env.client.get("/api/v1/audit/anchors")
    assert body.status_code == 200
    data = body.json()
    assert data["status"]["state"] == "current" and len(data["items"]) == 1
    assert data["items"][0]["object_key"].startswith(prefix_for(env.scope.tenant_id))
    assert str(env.foreign_scope.tenant_id) not in body.text
    verify_body = env.client.get("/api/v1/audit/verify").json()
    assert verify_body["anchor_status"]["state"] == "current"
    assert verify_body["anchor_status"]["custody"] == "local_lab_not_independent"
    append_event(env)
    assert env.client.get("/api/v1/audit/verify").json()["anchor_status"]["state"] == "behind"
    rewrite_consistently(env)
    assert env.client.get("/api/v1/audit/verify").json()["anchor_status"]["state"] == "mismatch"
    for role in ("viewer", "analyst"):
        signin(env, role)
        assert env.client.get("/api/v1/audit/anchors").status_code == 403
    signin(env, "foreign", tenant="lab-b")
    foreign = env.client.get("/api/v1/audit/anchors").json()
    assert foreign["status"]["state"] == "behind"  # signing in appended a login event
    assert foreign["items"][0]["object_key"].startswith(prefix_for(env.foreign_scope.tenant_id))
    assert env.client.get("/api/v1/audit/anchors?tenant_id=x").status_code == 422


def test_anchor_status_is_none_before_any_anchor(auth_env: AuthEnvironment) -> None:
    signin(auth_env)
    result = auth_env.client.get("/api/v1/audit/verify").json()
    assert result["anchor_status"] == {
        "state": "none",
        "anchor_count": 0,
        "anchored_sequence": None,
        "anchored_at": None,
        "retain_until": None,
        "events_since_anchor": None,
        "custody": "local_lab_not_independent",
    }


def test_a_store_outage_degrades_without_blocking_ingestion(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env.auth
    bucket, key = FakeLockedBucket(env.clock), signer()
    bucket.down = True
    with pytest.raises(AnchorRefused, match="anchor_store_unavailable"):
        anchor(env, bucket, key)
    assert run_anchor(env.engine, bucket, key, slug="lab-a", retention_days=1) == 3
    with transaction(env.engine) as session:
        assert session.scalar(select(AuditAnchor)) is None
    beat = env.client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(sensor_env), json=heartbeat_body()
    )
    assert beat.status_code in {200, 201, 202}, beat.text
    assert env.client.get("/api/v1/audit/verify").json()["anchor_status"]["state"] == "none"
    bucket.down = False
    assert run_anchor(env.engine, bucket, key, slug="lab-a", retention_days=1) == 0
    assert report("lab-a", verify(env, bucket, key)) == 0


def test_report_exit_codes(lab) -> None:
    env, bucket, key = lab
    anchor(env, bucket, key)
    bucket.down = True
    assert report("t", verify(env, bucket, key, database=False)) == 3
    bucket.down = False
    rewrite_consistently(env)
    assert report("t", verify(env, bucket, key)) == 2


def test_signing_key_secret_format() -> None:
    private = Ed25519PrivateKey.generate()
    from cryptography.hazmat.primitives import serialization

    seed = private.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    restored = AnchorSigner.from_secret(base64.b64encode(seed).decode())
    assert restored.key_id == AnchorSigner(private).key_id
    assert "seed" not in repr(restored) and str(base64.b64encode(seed).decode()) not in repr(
        restored
    )
    for bad in ("", "not base64!", base64.b64encode(b"short").decode()):
        with pytest.raises(AnchorRefused):
            AnchorSigner.from_secret(bad)


# ---- migration ------------------------------------------------------------------------------


def test_anchor_rows_are_append_only_and_migration_roundtrips(lab) -> None:
    env, bucket, key = lab
    anchor(env, bucket, key)
    for statement in (
        "UPDATE audit_anchors SET last_sequence = last_sequence",
        "DELETE FROM audit_anchors",
        "TRUNCATE audit_anchors",
    ):
        with pytest.raises(DBAPIError, match="append-only"):
            with transaction(env.engine) as session:
                session.execute(text(statement))
    with pytest.raises(RuntimeError, match="anchors exist"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0050_sensor_certificates")
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        connection.exec_driver_sql("ALTER TABLE audit_anchors DISABLE TRIGGER USER")
        connection.exec_driver_sql("DELETE FROM audit_anchors")
        connection.exec_driver_sql("ALTER TABLE audit_anchors ENABLE TRIGGER USER")
        command.downgrade(migration_config(connection), "0050_sensor_certificates")
        assert connection.scalar(text("SELECT to_regclass('audit_anchors')")) is None
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        assert connection.scalar(text("SELECT to_regclass('audit_anchors')")) is not None
