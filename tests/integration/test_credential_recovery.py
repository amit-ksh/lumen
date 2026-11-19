"""Verify archived sensor proof-erasure authority against actual PostgreSQL."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.service import AuditActor, append_audit
from mediguard_api.db import transaction
from mediguard_api.retention import recovery
from mediguard_api.retention.models import CredentialRetentionRun, RetentionPolicyRevision
from mediguard_api.retention.recovery_record import RecoveryRecord, TenantRecord
from mediguard_api.sensors.models import SensorCredential

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_credential_retention import add_revoked, approve
from tests.integration.test_session_retention import policy

pytestmark = pytest.mark.postgres


@pytest.fixture
def credential_review(sensor_env):
    env = sensor_env
    headers = mutation_headers(env.info)
    policy(env.auth, headers, revoked_credential_days=1)
    identifiers = add_revoked(env.auth, UUID(env.sensor["id"]), 2)
    return env, headers, identifiers


def test_older_snapshot_cannot_lose_erasure_approval(credential_review):
    env, headers, _ = credential_review
    with recovery.snapshot(env.auth.engine) as prior:
        pre_cleanup = recovery.capture_record(prior)
        response = approve(env, headers)
        assert response.status_code == 200 and response.json()["proofs_erased"] == 2
        with recovery.snapshot(env.auth.engine) as accepted:
            trusted = recovery.capture_record(accepted)
            assert trusted.version == 4
            assert recovery.check_record(trusted, accepted) == recovery.RecoveryCoverage(
                2, 0, 0, 1, 2
            )
            with pytest.raises(
                recovery.RecoveryBlocked, match="missing_credential_retention_receipt"
            ):
                recovery.check_coverage(accepted, prior)
            with pytest.raises(recovery.RecoveryBlocked, match="audit_lineage_mismatch"):
                recovery.check_record(pre_cleanup, accepted)
        with pytest.raises(recovery.RecoveryBlocked, match="missing_credential_retention_receipt"):
            recovery.check_record(trusted, prior)


def version_two(record):
    return RecoveryRecord(
        version=2,
        tenants=tuple(
            TenantRecord(
                tenant_id=entry.tenant_id,
                audit_hashes=entry.audit_hashes,
                fence_count=entry.fence_count,
                binding_sha256=entry.binding_sha256,
                session_receipt_count=entry.session_receipt_count,
                session_receipt_sha256=entry.session_receipt_sha256,
            )
            for entry in record.tenants
        ),
    )


def test_legacy_record_requires_full_audit_and_no_credential_receipt(credential_review):
    env, headers, _ = credential_review
    with recovery.snapshot(env.auth.engine) as prior:
        harmless = version_two(recovery.capture_record(prior))
        assert recovery.check_record(harmless, prior) == recovery.RecoveryCoverage(2, 0)
        assert approve(env, headers).status_code == 200
        with recovery.snapshot(env.auth.engine) as accepted:
            missing_class = version_two(recovery.capture_record(accepted))
            for candidate in (prior, accepted):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="credential_retention_record_required"
                ):
                    recovery.check_record(missing_class, candidate)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("marker_removed", "credential_retention_marker_mismatch"),
        ("same_count_other_credential", "credential_retention_receipt_mismatch"),
        ("revocation_after_cutoff", "credential_retention_marker_mismatch"),
        ("different_revocation_history", "credential_retention_receipt_mismatch"),
        ("policy_rationale", "credential_retention_receipt_mismatch"),
        ("incorrect_count", "credential_retention_marker_mismatch"),
        ("duplicate_audit", "credential_retention_audit_mismatch"),
    ],
)
def test_recovery_refuses_altered_credential_authority(credential_review, change, reason):
    env, headers, identifiers = credential_review
    auth = env.auth
    response = approve(env, headers)
    assert response.status_code == 200 and response.json()["proofs_erased"] == 2
    run_id = UUID(response.json()["id"])
    (other_id,) = add_revoked(auth, UUID(env.sensor["id"]), 1)
    with recovery.snapshot(auth.engine) as reference:
        record = recovery.capture_record(reference)
        with transaction(auth.engine) as writer:
            row = writer.get(SensorCredential, identifiers[0])
            receipt = writer.get(CredentialRetentionRun, (auth.scope.tenant_id, run_id))
            assert row is not None and receipt is not None
            if change in {"marker_removed", "same_count_other_credential"}:
                row.proof_erasure_run_id = None
                row.token_hash = row.key_id = row.id.hex * 2
                if change == "same_count_other_credential":
                    other = writer.get(SensorCredential, other_id)
                    assert other is not None
                    other.proof_erasure_run_id = run_id
                    other.token_hash = other.key_id = None
            elif change == "revocation_after_cutoff":
                row.revoked_at = receipt.cutoff_at + timedelta(microseconds=1)
            elif change == "different_revocation_history":
                row.revocation_reason = "Different synthetic revocation rationale"
            elif change == "policy_rationale":
                previous = writer.get(RetentionPolicyRevision, (auth.scope.tenant_id, 1))
                assert previous is not None
                previous.rationale = "Different synthetic retention rationale"
            elif change == "incorrect_count":
                receipt.proofs_erased = 1
            else:
                append_audit(
                    writer,
                    auth.scope,
                    actor=AuditActor(actor_type="user", user_id=auth.ids["admin"]),
                    action="retention.credential_proofs_erased",
                    resource_type="credential_retention_run",
                    resource_id=run_id,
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


def test_existing_exact_receipts_preserve_authority_across_new_unrelated_audit(credential_review):
    env, headers, _ = credential_review
    assert approve(env, headers).status_code == 200
    with recovery.snapshot(env.auth.engine) as prior:
        assert recovery.capture_record(prior).version == 4
        signin(env.auth, "viewer")
        with recovery.snapshot(env.auth.engine) as accepted:
            trusted = recovery.capture_record(accepted)
            assert recovery.check_coverage(accepted, prior) == recovery.RecoveryCoverage(
                2, 0, 0, 1, 2
            )
        assert recovery.check_record(trusted, prior) == recovery.RecoveryCoverage(2, 0, 0, 1, 2)
