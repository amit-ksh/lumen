from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.db import transaction
from mediguard_api.retention import recovery
from mediguard_api.retention.recovery_record import RecoveryRecord, TenantRecord
from mediguard_api.saved_filters.models import (
    SavedFilter,
    SavedFilterExpiry,
    SavedFilterRetentionPolicy,
    SavedFilterRetentionRun,
)
from sqlalchemy import select, text

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_saved_filter_retention import approve, save, set_period

pytestmark = pytest.mark.postgres
LATER_COVERAGE = {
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


@pytest.fixture
def review(auth_env):
    env = auth_env
    for user, resource in (("viewer", "alerts"), ("admin", "events")):
        headers = mutation_headers(signin(env, user))
        save(env, headers, "Fictional saved view", resource)
        assert set_period(env, headers, 0, 1).status_code == 200
    env.clock.now += timedelta(days=2)
    return env


def apply(env, user, operation=None, *, erased=1):
    response = approve(env, mutation_headers(signin(env, user)), 1, operation)
    assert response.status_code == 200
    assert response.json()["filters_removed"] == erased
    return UUID(response.json()["id"])


def version_four(record):
    return RecoveryRecord(
        version=4,
        tenants=tuple(
            TenantRecord.model_validate(entry.model_dump(exclude=LATER_COVERAGE))
            for entry in record.tenants
        ),
    )


def test_exact_recovery_keeps_same_reference_approvals_distinct_by_owner(review):
    env = review
    operation = uuid4()
    with recovery.snapshot(env.engine) as prior:
        older = version_four(recovery.capture_record(prior))
        assert recovery.check_record(older, prior) == recovery.RecoveryCoverage(2, 0)
        assert apply(env, "viewer", operation) == apply(env, "admin", operation) == operation
        with recovery.snapshot(env.engine) as accepted:
            record = recovery.capture_record(accepted)
            assert record.version == 9
            assert b"Fictional saved view" not in record.canonical_bytes()
            expected = recovery.RecoveryCoverage(
                2, 0, saved_filter_receipt_count=2, saved_filter_erasure_count=2
            )
            assert recovery.check_record(record, accepted) == expected
            assert recovery.check_coverage(accepted, accepted) == expected
            for verify in (
                lambda: recovery.check_record(record, prior),
                lambda: recovery.check_coverage(accepted, prior),
            ):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="missing_saved_filter_retention_receipt"
                ):
                    verify()
            for old_candidate in (prior, accepted):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="saved_filter_retention_record_required"
                ):
                    recovery.check_record(version_four(record), old_candidate)


def test_recovery_clock_uses_instants_across_local_time_fall_back(auth_env):
    env = auth_env
    env.clock.now = datetime(2026, 11, 1, 5, 45, tzinfo=UTC)
    headers = mutation_headers(signin(env, "viewer"))
    save(env, headers, "Fictional view from the first 01:45")
    assert set_period(env, headers, 0, 1).status_code == 200
    env.clock.now += timedelta(hours=24, minutes=45)
    apply(env, "viewer")
    with recovery.snapshot(env.engine) as reference:
        record = recovery.capture_record(reference)
        with recovery.snapshot(env.engine) as candidate:
            candidate.execute(text("SET LOCAL TIME ZONE 'America/New_York'"))
            assert recovery.capture_record(candidate).canonical_bytes() == record.canonical_bytes()
            assert recovery.check_coverage(reference, candidate).saved_filter_erasure_count == 1


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("missing_marker", "saved_filter_retention_marker_mismatch"),
        ("resurrected_filter", "saved_filter_retention_marker_mismatch"),
        ("unexpected_event_access", "saved_filter_retention_marker_mismatch"),
        ("future_save", "saved_filter_retention_marker_mismatch"),
        ("same_count_changed_marker", "saved_filter_retention_receipt_mismatch"),
        ("reassigned_marker", "saved_filter_retention_receipt_mismatch"),
        ("changed_policy_clock", "saved_filter_retention_receipt_mismatch"),
        ("duplicate_audit", "saved_filter_retention_audit_mismatch"),
    ],
)
def test_restore_refuses_changed_saved_filter_coverage(review, change, reason):
    env = review
    tenant, owner = env.scope.tenant_id, env.ids["viewer"]
    operation = apply(env, "viewer")
    second_operation = apply(env, "viewer", erased=0)
    with recovery.snapshot(env.engine) as trusted:
        record = recovery.capture_record(trusted)
        with transaction(env.engine) as writer:
            marker = writer.scalar(
                select(SavedFilterExpiry).where(
                    SavedFilterExpiry.tenant_id == tenant, SavedFilterExpiry.owner_id == owner
                )
            )
            assert marker is not None and marker.run_id == operation
            if change == "missing_marker":
                writer.delete(marker)
            elif change == "resurrected_filter":
                writer.add(
                    SavedFilter(
                        id=marker.filter_id,
                        tenant_id=tenant,
                        owner_id=owner,
                        resource=marker.resource,
                        name="Fictional revived filter",
                        schema_version=1,
                        version=marker.deleted_version,
                        filters={},
                        created_at=marker.last_saved_at,
                        updated_at=marker.last_saved_at,
                    )
                )
            elif change == "unexpected_event_access":
                marker.resource = "events"
            elif change == "future_save":
                marker.last_saved_at = env.clock.now
            elif change == "same_count_changed_marker":
                marker.deleted_version += 1
            elif change == "reassigned_marker":
                receipt = writer.get(SavedFilterRetentionRun, (tenant, owner, operation))
                other = writer.get(SavedFilterRetentionRun, (tenant, owner, second_operation))
                assert receipt is not None and other is not None
                marker.run_id = other.id
                receipt.filters_removed, other.filters_removed = 0, 1
            elif change == "changed_policy_clock":
                policy = writer.get(SavedFilterRetentionPolicy, (tenant, owner, 1))
                assert policy is not None
                policy.approved_at -= timedelta(hours=1)
            else:
                append_audit(
                    writer,
                    env.scope,
                    actor=AuditActor(actor_type="user", user_id=owner),
                    action="saved_filter.retention_applied",
                    resource_type="saved_filter_retention_run",
                    resource_id=operation,
                    request_id=uuid4(),
                    metadata=AuditMetadata(reason_code="retention_approved"),
                )
        with recovery.snapshot(env.engine) as candidate:
            if change == "duplicate_audit":
                with pytest.raises(recovery.RecoveryBlocked, match=reason):
                    recovery.capture_record(candidate)
                reason = "audit_lineage_mismatch"
            with pytest.raises(recovery.RecoveryBlocked, match=reason):
                recovery.check_record(record, candidate)
            with pytest.raises(recovery.RecoveryBlocked, match=reason):
                recovery.check_coverage(trusted, candidate)
