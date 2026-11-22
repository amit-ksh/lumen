from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.service import AuditActor, append_audit
from mediguard_api.db import transaction
from mediguard_api.retention import recovery
from mediguard_api.retention.models import HeartbeatRetentionRun, RetentionPolicyRevision
from mediguard_api.retention.recovery_record import RecoveryRecord, TenantRecord
from mediguard_api.sensors.models import SensorHeartbeat
from sqlalchemy import select

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_heartbeat_retention import approve, submit
from tests.integration.test_sensor_gaps import drain
from tests.integration.test_session_retention import policy

pytestmark = pytest.mark.postgres


@pytest.fixture
def heartbeat_review(sensor_env):
    env = sensor_env
    auth = env.auth
    for _ in range(4):
        submit(env)
        auth.clock.now += timedelta(seconds=20)
    drain(env)
    auth.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(auth))
    policy(auth, headers, heartbeat_diagnostics_days=1)
    return env, headers


def test_exact_record_protects_against_pre_erasure_restore(heartbeat_review):
    env, headers = heartbeat_review
    engine = env.auth.engine
    with recovery.snapshot(engine) as prior:
        recovery.capture_record(prior)
        approved = approve(env, headers, 1)
        assert approved.status_code == 200 and approved.json()["diagnostics_erased"] == 3
        with recovery.snapshot(engine) as accepted:
            record = recovery.capture_record(accepted)
            assert record.version == 9
            expected = recovery.RecoveryCoverage(
                2, 0, heartbeat_receipt_count=1, heartbeat_erasure_count=3
            )
            assert recovery.check_record(record, accepted) == expected
            assert recovery.check_coverage(accepted, accepted) == expected
            with pytest.raises(
                recovery.RecoveryBlocked, match="missing_heartbeat_retention_receipt"
            ):
                recovery.check_record(record, prior)
            with pytest.raises(
                recovery.RecoveryBlocked, match="missing_heartbeat_retention_receipt"
            ):
                recovery.check_coverage(accepted, prior)


def version_three(record):
    return RecoveryRecord(
        version=3,
        tenants=tuple(
            TenantRecord.model_validate(
                entry.model_dump(
                    exclude={
                        "heartbeat_receipt_count",
                        "heartbeat_erasure_count",
                        "heartbeat_sha256",
                        "saved_filter_receipt_count",
                        "saved_filter_erasure_count",
                        "saved_filter_sha256",
                        "investigation_hold_count",
                        "investigation_hold_sha256",
                        "investigation_retirement_count",
                        "positive_expiry_count",
                        "positive_expiry_sha256",
                        "investigation_retirement_sha256",
                    }
                )
            )
            for entry in record.tenants
        ),
    )


def test_v3_requires_complete_audit_and_no_heartbeat_receipt(heartbeat_review):
    env, headers = heartbeat_review
    auth = env.auth
    with recovery.snapshot(auth.engine) as prior:
        safe = version_three(recovery.capture_record(prior))
        assert recovery.check_record(safe, prior) == recovery.RecoveryCoverage(2, 0)
        signin(auth, "viewer")
        with recovery.snapshot(auth.engine) as newer:
            legacy = version_three(recovery.capture_record(newer))
            with pytest.raises(
                recovery.RecoveryBlocked, match="heartbeat_retention_record_required"
            ):
                recovery.check_record(legacy, prior)
            assert recovery.check_record(
                recovery.capture_record(newer), prior
            ) == recovery.RecoveryCoverage(2, 0)
        headers = mutation_headers(signin(auth))
        assert approve(env, headers, 1).status_code == 200
        with recovery.snapshot(auth.engine) as accepted:
            record = version_three(recovery.capture_record(accepted))
            with pytest.raises(
                recovery.RecoveryBlocked, match="heartbeat_retention_record_required"
            ):
                recovery.check_record(record, accepted)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("missing_marker", "heartbeat_retention_marker_mismatch"),
        ("latest_marker", "heartbeat_retention_marker_mismatch"),
        ("replay_facts", "heartbeat_retention_receipt_mismatch"),
        ("same_count_reassigned", "heartbeat_retention_receipt_mismatch"),
        ("policy_rationale", "heartbeat_retention_receipt_mismatch"),
        ("duplicate_audit", "heartbeat_retention_audit_mismatch"),
    ],
)
def test_restore_refuses_changed_heartbeat_authority(heartbeat_review, change, reason):
    env, headers = heartbeat_review
    auth = env.auth
    response = approve(env, headers, 1)
    assert response.status_code == 200 and response.json()["diagnostics_erased"] == 3
    operation = UUID(response.json()["id"])
    second = approve(env, headers, 1)
    assert second.status_code == 200 and second.json()["diagnostics_erased"] == 0
    other_operation = UUID(second.json()["id"])
    with recovery.snapshot(auth.engine) as reference:
        record = recovery.capture_record(reference)
        with transaction(auth.engine) as writer:
            rows = writer.scalars(
                select(SensorHeartbeat)
                .where(SensorHeartbeat.tenant_id == auth.scope.tenant_id)
                .order_by(SensorHeartbeat.sequence)
            ).all()
            first, latest = rows[0], rows[-1]
            assert first.diagnostic_erasure_run_id == operation
            if change in ("missing_marker", "latest_marker"):
                first.diagnostic_erasure_run_id = None
                first.reported_capture_state = "running"
                if change == "latest_marker":
                    latest.diagnostic_erasure_run_id = operation
                    latest.reported_capture_state = None
                    latest.forwarder_version = latest.zeek_version = None
                    latest.capture_drops = latest.pending_records = None
            elif change == "replay_facts":
                first.request_hash = "f" * 64
            elif change == "same_count_reassigned":
                receipt = writer.get(HeartbeatRetentionRun, (auth.scope.tenant_id, operation))
                other = writer.get(HeartbeatRetentionRun, (auth.scope.tenant_id, other_operation))
                assert receipt is not None and other is not None
                first.diagnostic_erasure_run_id = other.id
                receipt.diagnostics_erased, other.diagnostics_erased = 2, 1
            elif change == "policy_rationale":
                revision = writer.get(RetentionPolicyRevision, (auth.scope.tenant_id, 1))
                assert revision is not None
                revision.rationale = "Different synthetic heartbeat retention rationale"
            else:
                append_audit(
                    writer,
                    auth.scope,
                    actor=AuditActor(actor_type="user", user_id=auth.ids["admin"]),
                    action="retention.heartbeat_diagnostics_erased",
                    resource_type="heartbeat_retention_run",
                    resource_id=operation,
                    request_id=uuid4(),
                )
        with recovery.snapshot(auth.engine) as candidate:
            if change == "duplicate_audit":
                with pytest.raises(recovery.RecoveryBlocked, match=reason):
                    recovery.capture_record(candidate)
                reason = "audit_lineage_mismatch"
            with pytest.raises(recovery.RecoveryBlocked, match=reason):
                recovery.check_record(record, candidate)
            with pytest.raises(recovery.RecoveryBlocked, match=reason):
                recovery.check_coverage(reference, candidate)
