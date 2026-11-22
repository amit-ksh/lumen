"""Resume bounded authorized removal without losing audit or replay fences."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import POSITIVE_CHUNK_ACTION
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.detection.models import AlertMatch
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import IngestBatch, IngestResult, NetworkEvent
from mediguard_api.retention import positive_erasure, positive_expiry, recovery
from mediguard_api.retention import positive_erasure_progress as worker
from mediguard_api.retention.models import PositiveErasureChunk
from mediguard_api.retention.recovery_record import RecoveryBlocked
from sqlalchemy import func, insert, select, text, update

from tests.conftest import migration_config
from tests.integration.test_failure_windows import records
from tests.integration.test_ingestion import body, send
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_evidence_review import path
from tests.integration.test_positive_evidence_timing import timing_case as timing_case
from tests.integration.test_positive_expiry_approval import approve, intent
from tests.integration.test_positive_expiry_grouping import replay
from tests.integration.test_positive_expiry_storage import approval_scope as approval_scope
from tests.integration.test_retention_approval import authorized
from tests.integration.test_source_completion import complete

pytestmark = pytest.mark.postgres


def _authorized_plan(sensor_env, source):
    env = sensor_env.auth
    expiry = approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))
    with authorized(sensor_env, write=False) as context:
        plan = positive_erasure.review(context, expiry.id)
    with authorized(sensor_env) as context:
        authority = positive_erasure.authorize(
            context,
            expiry.id,
            positive_erasure.ErasureAuthorization(
                operation_id=uuid4(), confirm_erasure=True, plan_sha256=plan.sha256
            ),
            uuid4(),
        )
    return expiry, plan, authority


def test_chunk_failure_is_atomic_and_concurrent_retry_removes_once(
    approval_scope, sensor_env, monkeypatch
):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    expiry, plan, authority = _authorized_plan(sensor_env, source)
    with transaction(env.engine) as session, pytest.raises(ApiError, match="^not_found$"):
        worker.advance(session, env.foreign_scope, authority.id, expected_step=0)
    tenant = env.scope.tenant_id
    match_count = select(func.count()).select_from(AlertMatch).where(AlertMatch.tenant_id == tenant)
    chunks = (
        select(func.count())
        .select_from(PositiveErasureChunk)
        .where(
            PositiveErasureChunk.tenant_id == tenant,
            PositiveErasureChunk.erasure_id == authority.id,
        )
    )

    append_audit = worker.append_audit

    def fail(*args, **kwargs):
        append_audit(*args, **kwargs)
        raise RuntimeError("rehearsed audit fault")

    with recovery.snapshot(env.engine) as before:
        record = recovery.capture_record(before)
    with monkeypatch.context() as m, transaction(env.engine) as session:
        m.setattr(worker, "append_audit", fail)
        with pytest.raises(RuntimeError, match="rehearsed audit fault"):
            worker.advance(session, env.scope, authority.id, expected_step=0)
        assert session.scalar(match_count) == plan.phases[0].rows
        assert session.scalar(chunks) == 0
        assert (
            session.scalar(
                select(AuditEvent.id).where(
                    AuditEvent.tenant_id == tenant,
                    AuditEvent.action == POSITIVE_CHUNK_ACTION,
                    AuditEvent.resource_id == authority.id,
                )
            )
            is None
        )

    with transaction(env.engine) as held:
        lock_tenant(held, env.scope, write=True)
        with transaction(env.engine) as waiting:
            with pytest.raises(ApiError, match="^erasure_lock_busy$"):
                worker.advance(waiting, env.scope, authority.id, expected_step=0)
            assert waiting.scalar(match_count) == plan.phases[0].rows
            assert waiting.scalar(chunks) == 0

    barrier = Barrier(2, timeout=5)

    def attempt(_):
        barrier.wait()
        try:
            with transaction(env.engine) as session:
                return worker.advance(session, env.scope, authority.id, expected_step=0)
        except ApiError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, range(2)))
    (first,) = (row for row in outcomes if isinstance(row, worker.Progress))
    (rejected,) = (row for row in outcomes if isinstance(row, str))
    assert rejected in {"erasure_step_conflict", "erasure_lock_busy"}
    assert first == worker.Progress(1, 1, plan.phases[0].rows)
    with (
        transaction(env.engine) as session,
        pytest.raises(ApiError, match="^erasure_step_conflict$"),
    ):
        worker.advance(session, env.scope, authority.id, expected_step=0)
    with transaction(env.engine) as session:
        assert session.scalar(match_count) == 0
        assert session.scalar(chunks) == 1
        chunk = session.get(PositiveErasureChunk, (tenant, authority.id, 1))
        assert chunk is not None and chunk.initial_seal is not None
        audit = session.get(AuditEvent, chunk.audit_id)
        assert audit is not None and audit.action == POSITIVE_CHUNK_ACTION
        assert audit.resource_id == authority.id and audit.actor_type == "system"

    with authorized(sensor_env, write=False) as context:
        assert positive_expiry.receipt(context, expiry.id) == expiry
    with recovery.snapshot(env.engine) as active:
        assert recovery.capture_record(active).version == 11
        with pytest.raises(RecoveryBlocked, match="^audit_lineage_mismatch$"):
            recovery.check_record(record, active)

    with transaction(env.engine) as session:
        savepoint = session.begin_nested()
        try:
            session.execute(
                update(PositiveErasureChunk)
                .where(
                    PositiveErasureChunk.tenant_id == tenant,
                    PositiveErasureChunk.erasure_id == authority.id,
                    PositiveErasureChunk.step == 1,
                )
                .values(prefix_sha256="0" * 64)
            )
            with pytest.raises(ApiError, match="^erasure_progress_unavailable$"):
                worker.advance(session, env.scope, authority.id, expected_step=1)
        finally:
            savepoint.rollback()
    with transaction(env.engine) as session:
        assert worker.advance(session, env.scope, authority.id, expected_step=1).next_phase == 2


def _duplicate_ingest_history(env, source_id):
    tenant = env.scope.tenant_id
    with transaction(env.engine) as session:
        batch = session.scalar(
            select(IngestBatch)
            .where(IngestBatch.tenant_id == tenant, IngestBatch.source_session_id == source_id)
            .limit(1)
        )
        assert batch is not None
        event_id = session.scalar(
            select(NetworkEvent.id)
            .where(
                NetworkEvent.tenant_id == tenant,
                NetworkEvent.source_session_id == source_id,
            )
            .limit(1)
        )
        assert event_id is not None
        identifiers = [uuid4() for _ in range(505)]
        session.execute(
            insert(IngestBatch),
            [
                dict(
                    id=identifier,
                    tenant_id=tenant,
                    sensor_id=batch.sensor_id,
                    source_session_id=source_id,
                    batch_key=uuid4(),
                    request_hash=batch.request_hash,
                    input_count=1,
                    received_at=batch.received_at,
                )
                for identifier in identifiers
            ],
        )
        session.execute(
            insert(IngestResult),
            [
                dict(
                    tenant_id=tenant,
                    batch_id=identifier,
                    source_session_id=source_id,
                    index=0,
                    outcome="duplicate",
                    code="ok",
                    event_id=event_id,
                )
                for identifier in identifiers
            ],
        )


def test_run_splits_large_phase_and_resumes_to_exact_scope_absence(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    tenant, source_id = env.scope.tenant_id, values["review_source_id"]
    source = {"id": str(source_id)}
    _duplicate_ingest_history(env, source_id)
    expiry, plan, authority = _authorized_plan(sensor_env, source)
    successor = UUID(replay(sensor_env))
    progress = worker.Progress(0, 0, 0)
    bound_splits = []
    for _ in range(len(plan.phases) + 4):
        previous = progress
        with transaction(env.engine) as session:
            progress = worker.advance(session, env.scope, authority.id, expected_step=previous.step)
        if progress.next_phase == previous.next_phase:
            assert progress.removed == 500
            phase_table = plan.phases[previous.next_phase].table
            bound_splits.append(phase_table)
            if phase_table == "ingest_results":
                with transaction(env.engine) as session:
                    savepoint = session.begin_nested()
                    try:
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
                        session.flush()
                        with pytest.raises(ApiError, match="^erasure_progress_unavailable$"):
                            worker.advance(
                                session, env.scope, authority.id, expected_step=progress.step
                            )
                    finally:
                        savepoint.rollback()
        if progress.next_phase == len(plan.phases):
            break
    assert progress.next_phase == len(plan.phases)
    assert bound_splits == ["ingest_results", "ingest_batches"]
    with transaction(env.engine) as session:
        for table, predicate in positive_erasure.targets(plan.scope):
            assert not session.scalar(select(select(table).where(predicate).exists()))
        successor_events = (
            select(func.count())
            .select_from(NetworkEvent)
            .where(NetworkEvent.tenant_id == tenant, NetworkEvent.source_session_id == successor)
        )
        assert session.scalar(successor_events) == 6
        assert worker.advance(session, env.scope, authority.id, expected_step=progress.step) == (
            worker.Progress(progress.step, progress.next_phase, 0)
        )
        assert session.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
    with authorized(sensor_env, write=False) as context:
        assert positive_expiry.receipt(context, expiry.id) == expiry
    replayed = send(sensor_env, body(source, records=records("failures")))
    assert replayed.status_code == 410 and replayed.json()["error"]["code"] == "source_expired"
    assert complete(sensor_env, source).status_code == 410
    with pytest.raises(RuntimeError, match="removal progress requires a recovery decision"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0036_positive_evidence_erasure")
