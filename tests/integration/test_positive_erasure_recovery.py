"""Keep exact positive evidence and deletion proofs across recovery snapshots."""

from hashlib import sha256
from uuid import uuid4

import pytest
from mediguard_api.db import transaction
from mediguard_api.detection.models import AlertMatch, NetworkIncident
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import IngestBatch, IngestResult
from mediguard_api.retention import positive_erasure, recovery
from mediguard_api.retention import positive_erasure_progress as worker
from mediguard_api.retention.models import PositiveErasureChunk
from mediguard_api.retention.recovery_record import RecoveryBlocked, RecoveryRecord, read_record
from sqlalchemy import delete, insert, select, text, update

from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_erasure_progress import (
    _authorized_plan,
    _duplicate_ingest_history,
)
from tests.integration.test_positive_evidence_timing import timing_case as timing_case
from tests.integration.test_positive_expiry_storage import approval_scope as approval_scope
from tests.integration.test_retention_approval import authorized

pytestmark = pytest.mark.postgres


def test_exact_recovery_at_retained_partial_and_completed_stages(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source_id = values["review_source_id"]
    source = {"id": str(source_id)}
    _duplicate_ingest_history(env, source_id)
    expiry, plan, authority = _authorized_plan(sensor_env, source)

    with recovery.snapshot(env.engine) as retained:
        retained_record = recovery.capture_record(retained)
        assert retained_record.version == 10
        stage = worker.Progress(0, 0, 0)
        results_phase = next(
            i for i, phase in enumerate(plan.phases) if phase.table == "ingest_results"
        )
        for _ in range(results_phase + 1):
            with transaction(env.engine) as session:
                stage = worker.advance(session, env.scope, authority.id, expected_step=stage.step)
        assert stage.next_phase == results_phase and stage.removed == 500

        with recovery.snapshot(env.engine) as partial:
            captured = recovery.capture_record(partial)
            assert captured.version == 11
            content = captured.canonical_bytes()
            assert str(authority.id).encode() not in content
            partial_record = read_record(content, sha256(content).hexdigest())
            legacy = RecoveryRecord(
                version=10,
                tenants=tuple(
                    row.model_copy(
                        update={"positive_progress_count": None, "positive_progress_sha256": None}
                    )
                    for row in captured.tenants
                ),
            )
            with pytest.raises(
                RecoveryBlocked, match="^positive_evidence_erasure_progress_record_required$"
            ):
                recovery.check_record(legacy, partial)
            assert tuple(row.positive_expiry_sha256 for row in captured.tenants) == tuple(
                row.positive_expiry_sha256 for row in retained_record.tenants
            )
            assert tuple(row.investigation_retirement_sha256 for row in captured.tenants) == tuple(
                row.investigation_retirement_sha256 for row in retained_record.tenants
            )
            with recovery.snapshot(env.engine) as matching:
                assert recovery.check_record(partial_record, matching).positive_progress_count == 1
                assert recovery.check_coverage(partial, matching).positive_progress_count == 1
            with pytest.raises(
                RecoveryBlocked, match="^positive_evidence_erasure_progress_mismatch$"
            ):
                recovery.check_coverage(partial, retained)
            with pytest.raises(
                RecoveryBlocked, match="^positive_evidence_erasure_progress_mismatch$"
            ):
                recovery.check_record(partial_record, retained)

            with authorized(sensor_env) as context:
                assert (
                    positive_erasure.authorize(
                        context,
                        expiry.id,
                        positive_erasure.ErasureAuthorization(
                            confirm_erasure=True,
                            operation_id=authority.id,
                            plan_sha256=plan.sha256,
                        ),
                        uuid4(),
                    )
                    == authority
                )
            while stage.next_phase < len(plan.phases):
                with transaction(env.engine) as session:
                    stage = worker.advance(
                        session, env.scope, authority.id, expected_step=stage.step
                    )
            with (
                recovery.snapshot(env.engine) as completed,
                recovery.snapshot(env.engine) as matching,
            ):
                final = recovery.capture_record(completed)
                assert final.version == 11
                assert recovery.check_coverage(completed, matching).positive_progress_count == 1
                assert recovery.check_record(final, matching).positive_progress_count == 1
                for prior in (retained, partial):
                    with pytest.raises(
                        RecoveryBlocked, match="^positive_evidence_erasure_progress_mismatch$"
                    ):
                        recovery.check_coverage(completed, prior)
                    with pytest.raises(
                        RecoveryBlocked, match="^positive_evidence_erasure_progress_mismatch$"
                    ):
                        recovery.check_record(final, prior)
            with authorized(sensor_env, write=False) as context:
                assert positive_erasure.receipt(context, authority.id) == authority


@pytest.mark.parametrize(
    "damage", ("future", "restored-row", "missing-step", "bad-prefix", "seal-scope")
)
def test_restore_rejects_missing_or_changed_evidence_in_progress(
    approval_scope, sensor_env, damage
):
    env, values, _, retired = approval_scope
    tenant, source_id = env.scope.tenant_id, values["review_source_id"]
    source = {"id": str(source_id)}
    _, plan, authority = _authorized_plan(sensor_env, source)
    with transaction(env.engine) as session:
        if damage == "restored-row":
            match = (
                session.execute(
                    select(AlertMatch.__table__)
                    .where(AlertMatch.tenant_id == tenant)
                    .order_by(AlertMatch.alert_id, AlertMatch.evaluation_id)
                    .limit(1)
                )
                .mappings()
                .one()
            )
        assert plan.phases[0].table == "alert_matches"
        assert worker.advance(session, env.scope, authority.id, expected_step=0).removed > 0
    with recovery.snapshot(env.engine) as reference:
        trusted = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            step = (
                PositiveErasureChunk.tenant_id == tenant,
                PositiveErasureChunk.erasure_id == authority.id,
                PositiveErasureChunk.step == 1,
            )
            if damage == "future":
                result = session.execute(
                    update(IngestBatch)
                    .where(
                        IngestBatch.tenant_id == tenant, IngestBatch.source_session_id == source_id
                    )
                    .values(request_hash="0" * 64)
                )
                assert result.rowcount > 0
            elif damage == "restored-row":
                session.execute(insert(AlertMatch), dict(match))
            elif damage == "missing-step":
                session.execute(delete(PositiveErasureChunk).where(*step))
            elif damage == "bad-prefix":
                session.execute(
                    update(PositiveErasureChunk).where(*step).values(prefix_sha256="0" * 64)
                )
            else:
                session.execute(
                    update(NetworkIncident)
                    .where(NetworkIncident.tenant_id == tenant, NetworkIncident.id == retired)
                    .values(updated_at=NetworkIncident.updated_at + text("interval '1 second'"))
                )
        with recovery.snapshot(env.engine) as changed:
            for verify, expected in (
                (recovery.check_coverage, reference),
                (recovery.check_record, trusted),
            ):
                with pytest.raises(
                    RecoveryBlocked, match="^positive_evidence_erasure_progress_mismatch$"
                ):
                    verify(expected, changed)
    with authorized(sensor_env, write=False) as context:
        with pytest.raises(ApiError, match="^erasure_progress_unavailable$"):
            positive_erasure.receipt(context, authority.id)


def test_partial_restore_rejects_changed_same_count_suffix(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    tenant, source_id = env.scope.tenant_id, values["review_source_id"]
    source = {"id": str(source_id)}
    _duplicate_ingest_history(env, source_id)
    _, plan, authority = _authorized_plan(sensor_env, source)
    stage = worker.Progress(0, 0, 0)
    results_phase = next(
        i for i, phase in enumerate(plan.phases) if phase.table == "ingest_results"
    )
    for _ in range(results_phase + 1):
        with transaction(env.engine) as session:
            stage = worker.advance(session, env.scope, authority.id, expected_step=stage.step)
    assert stage.next_phase == results_phase and stage.removed == 500
    with recovery.snapshot(env.engine) as reference:
        trusted = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            row = session.scalar(
                select(IngestResult)
                .where(
                    IngestResult.tenant_id == tenant,
                    IngestResult.source_session_id == source_id,
                )
                .limit(1)
            )
            assert row is not None and row.outcome in {"accepted", "duplicate"}
            row.outcome = "accepted" if row.outcome == "duplicate" else "duplicate"
        with recovery.snapshot(env.engine) as changed:
            for verify, expected in (
                (recovery.check_coverage, reference),
                (recovery.check_record, trusted),
            ):
                with pytest.raises(
                    RecoveryBlocked, match="^positive_evidence_erasure_progress_mismatch$"
                ):
                    verify(expected, changed)
