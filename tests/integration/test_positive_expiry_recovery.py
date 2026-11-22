"""Recover the exact approved positive evidence scope from isolated snapshots."""

from datetime import datetime
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from mediguard_api.db import transaction
from mediguard_api.detection.models import NetworkAlert, RuleEvaluation
from mediguard_api.detection.temporal_models import FailureWindowWitness
from mediguard_api.retention import recovery
from mediguard_api.retention.models import PositiveEvidenceExpirySource
from mediguard_api.retention.recovery_record import (
    RecoveryBlocked,
    RecoveryRecord,
    TenantRecord,
    read_record,
)
from mediguard_api.sources.models import SourceSession
from sqlalchemy import delete, select, update
from sqlalchemy import text as sql

from tests.integration.auth_support import signin
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_evidence_review import path
from tests.integration.test_positive_evidence_timing import timing_case as timing_case
from tests.integration.test_positive_expiry_approval import approve, intent
from tests.integration.test_positive_expiry_grouping import replay
from tests.integration.test_positive_expiry_storage import approval_scope as approval_scope

pytestmark = pytest.mark.postgres


def legacy_eight(record):
    return RecoveryRecord(
        version=8,
        tenants=tuple(
            TenantRecord.model_validate(
                entry.model_dump(exclude={"positive_expiry_count", "positive_expiry_sha256"})
            )
            for entry in record.tenants
        ),
    )


def test_portable_and_direct_restore_refuse_a_pre_approval_point(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    approval = intent(fetch(env.client, path(source))["timing"])
    with recovery.snapshot(env.engine) as before:
        before_record = recovery.capture_record(before)
        legacy = legacy_eight(before_record)
        encoded = legacy.canonical_bytes()
        assert recovery.check_record(read_record(encoded, sha256(encoded).hexdigest()), before)
        approved = approve(sensor_env, source, approval)
        with recovery.snapshot(env.engine) as reference, recovery.snapshot(env.engine) as restored:
            record = recovery.capture_record(reference)
            assert record.version == 9
            assert sum(entry.positive_expiry_count for entry in record.tenants) == 1
            content = record.canonical_bytes()
            assert str(approved.id).encode() not in content
            portable = read_record(content, sha256(content).hexdigest())
            assert recovery.check_coverage(reference, restored).positive_expiry_count == 1
            assert recovery.check_record(portable, restored).positive_expiry_count == 1
            with pytest.raises(RecoveryBlocked, match="positive_evidence_expiry_record_required"):
                recovery.check_record(legacy_eight(record), restored)
            with pytest.raises(RecoveryBlocked, match="positive_evidence_expiry_record_required"):
                recovery.check_record(legacy_eight(record), before)
            for verify, baseline in (
                (recovery.check_coverage, reference),
                (recovery.check_record, portable),
            ):
                with pytest.raises(RecoveryBlocked, match="missing_positive_evidence_expiry"):
                    verify(baseline, before)


@pytest.mark.parametrize(
    "damage", ["reopened_group", "missing_work", "missing_witness", "changed_replay_identity"]
)
def test_restore_requires_closed_groups_and_original_retained_rows(
    approval_scope, sensor_env, damage
):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    approved = approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))
    tenant = env.scope.tenant_id
    with recovery.snapshot(env.engine) as reference:
        reference.execute(sql("SET LOCAL TIME ZONE 'America/New_York'"))
        record = recovery.capture_record(reference)
        with recovery.snapshot(env.engine) as matching:
            assert recovery.capture_record(matching).canonical_bytes() == record.canonical_bytes()
        with transaction(env.engine) as session:
            if damage == "reopened_group":
                session.execute(
                    update(NetworkAlert)
                    .where(
                        NetworkAlert.tenant_id == tenant,
                        NetworkAlert.evidence_expiry_id == approved.id,
                    )
                    .values(evidence_expiry_id=None, expired_incident_id=None)
                )
            elif damage == "missing_work":
                evaluation = session.scalar(
                    select(RuleEvaluation.id)
                    .where(RuleEvaluation.tenant_id == tenant, RuleEvaluation.rule_id == "NET-001")
                    .limit(1)
                )
                assert evaluation is not None
                session.execute(
                    delete(RuleEvaluation).where(
                        RuleEvaluation.tenant_id == tenant, RuleEvaluation.id == evaluation
                    )
                )
            elif damage == "missing_witness":
                snapshot = session.scalar(
                    select(FailureWindowWitness.snapshot_id)
                    .where(
                        FailureWindowWitness.tenant_id == tenant,
                        FailureWindowWitness.source_session_id == UUID(source["id"]),
                    )
                    .limit(1)
                )
                assert snapshot is not None
                session.execute(
                    delete(FailureWindowWitness).where(
                        FailureWindowWitness.tenant_id == tenant,
                        FailureWindowWitness.snapshot_id == snapshot,
                        FailureWindowWitness.position == 0,
                    )
                )
            else:
                session.execute(
                    update(SourceSession)
                    .where(
                        SourceSession.tenant_id == tenant, SourceSession.id == UUID(source["id"])
                    )
                    .values(simulation_run_id=uuid4())
                )
        with recovery.snapshot(env.engine) as changed:
            for check, baseline in (
                (recovery.check_coverage, reference),
                (recovery.check_record, record),
            ):
                with pytest.raises(RecoveryBlocked, match="positive_evidence_expiry_mismatch"):
                    check(baseline, changed)


def test_restored_approval_preserves_receipt_despite_a_fresh_successor(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))
    with recovery.snapshot(env.engine) as earlier:
        replay(sensor_env)
        with recovery.snapshot(env.engine) as reference:
            trusted = recovery.capture_record(reference)
            assert recovery.check_coverage(reference, earlier).positive_expiry_count == 1
            assert recovery.check_record(trusted, earlier).positive_expiry_count == 1


def test_restore_rejects_a_missing_secondary_source_fence(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    secondary = UUID(replay(sensor_env))
    review = fetch(env.client, path(source))
    assert review["source_count"] == 2
    env.clock.now = datetime.fromisoformat(review["timing"]["eligible_at"])
    signin(env)
    approved = approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))
    assert approved.source_count == 2
    with recovery.snapshot(env.engine) as reference:
        trusted = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            session.execute(
                delete(PositiveEvidenceExpirySource).where(
                    PositiveEvidenceExpirySource.tenant_id == env.scope.tenant_id,
                    PositiveEvidenceExpirySource.source_session_id == secondary,
                    PositiveEvidenceExpirySource.expiry_id == approved.id,
                )
            )
        with recovery.snapshot(env.engine) as candidate:
            for check, baseline in (
                (recovery.check_coverage, reference),
                (recovery.check_record, trusted),
            ):
                with pytest.raises(RecoveryBlocked, match="positive_evidence_expiry_mismatch"):
                    check(baseline, candidate)
