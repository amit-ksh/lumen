"""Authorize only the committed positive-evidence removal scope."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import POSITIVE_ERASURE_ACTION
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.errors import ApiError
from mediguard_api.retention import positive_erasure, recovery
from mediguard_api.retention.models import PositiveEvidenceErasure
from mediguard_api.retention.recovery_record import RecoveryBlocked, RecoveryRecord, read_record
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, OperationalError

from tests.conftest import migration_config
from tests.integration.auth_support import signin
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_evidence_review import path
from tests.integration.test_positive_evidence_timing import timing_case as timing_case
from tests.integration.test_positive_expiry_approval import approve, intent
from tests.integration.test_positive_expiry_storage import approval_scope as approval_scope
from tests.integration.test_retention_approval import authorized

pytestmark = pytest.mark.postgres


def test_durable_authorization_is_exact_idempotent_and_required_by_restore(
    approval_scope, sensor_env
):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    expiry = approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))
    with authorized(sensor_env, write=False) as context:
        plan = positive_erasure.review(context, expiry.id)
    request = positive_erasure.ErasureAuthorization(
        confirm_erasure=True, operation_id=uuid4(), plan_sha256=plan.sha256
    )
    with recovery.snapshot(env.engine) as before:
        assert recovery.capture_record(before).version == 9
        stale = request.model_copy(update={"plan_sha256": "0" * 64})
        with authorized(sensor_env) as context, pytest.raises(ApiError) as rejected:
            positive_erasure.authorize(context, expiry.id, stale, uuid4())
        assert rejected.value.code == "erasure_review_conflict"

        with pytest.raises(RuntimeError, match="rehearsed rollback"):
            with authorized(sensor_env) as context:
                positive_erasure.authorize(context, expiry.id, request, uuid4())
                raise RuntimeError("rehearsed rollback")

        with authorized(sensor_env, write=False) as context, pytest.raises(ApiError) as missing:
            positive_erasure.receipt(context, request.operation_id)
        assert missing.value.status == 404
        with transaction(env.engine) as session:
            assert (
                session.scalar(
                    select(AuditEvent.id).where(
                        AuditEvent.tenant_id == env.scope.tenant_id,
                        AuditEvent.action == POSITIVE_ERASURE_ACTION,
                    )
                )
                is None
            )

        with authorized(sensor_env) as context:
            recorded = positive_erasure.authorize(context, expiry.id, request, uuid4())
        assert recorded.id == request.operation_id
        assert recorded.expiry_id == expiry.id
        assert recorded.authorized_by == env.ids["admin"]
        assert recorded.retained_sha256 == plan.retained_sha256
        assert recorded.phase_manifest == plan.phases
        with authorized(sensor_env, write=False) as context:
            assert positive_erasure.receipt(context, recorded.id) == recorded
            assert positive_erasure.review(context, expiry.id) == plan
        with authorized(sensor_env) as context:
            assert positive_erasure.authorize(context, expiry.id, request, uuid4()) == recorded
        with authorized(sensor_env) as context, pytest.raises(ApiError) as rejected:
            positive_erasure.authorize(context, expiry.id, stale, uuid4())
        assert rejected.value.code == "operation_conflict"

        with recovery.snapshot(env.engine) as reference, recovery.snapshot(env.engine) as restored:
            after = recovery.capture_record(reference)
            assert after.version == 10
            assert sum(row.positive_erasure_count for row in after.tenants) == 1
            content = after.canonical_bytes()
            assert str(recorded.id).encode() not in content
            portable = read_record(content, sha256(content).hexdigest())
            assert recovery.check_record(portable, restored).positive_erasure_count == 1
            assert recovery.check_coverage(reference, restored).positive_erasure_count == 1
            legacy = RecoveryRecord(
                version=9,
                tenants=tuple(
                    row.model_copy(
                        update={"positive_erasure_count": None, "positive_erasure_sha256": None}
                    )
                    for row in after.tenants
                ),
            )
            with pytest.raises(RecoveryBlocked, match="positive_evidence_erasure_record_required"):
                recovery.check_record(legacy, restored)
            with pytest.raises(RecoveryBlocked, match="missing_positive_evidence_erasure"):
                recovery.check_coverage(reference, before)
            with pytest.raises(RecoveryBlocked, match="missing_positive_evidence_erasure"):
                recovery.check_record(portable, before)


@pytest.mark.parametrize("bad", [False, 1, "true", None])
def test_execution_requires_strict_explicit_consent(bad):
    with pytest.raises(ValidationError):
        positive_erasure.ErasureAuthorization(
            operation_id=uuid4(), plan_sha256="b" * 64, confirm_erasure=bad
        )


def test_roles_and_competing_authority_share_only_one_scope(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    expiry = approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))
    with authorized(sensor_env, write=False) as context:
        plan = positive_erasure.review(context, expiry.id)
    requests = [
        positive_erasure.ErasureAuthorization(
            confirm_erasure=True, operation_id=uuid4(), plan_sha256=plan.sha256
        )
        for _ in range(2)
    ]
    for role, tenant, expected in (
        ("viewer", "lab-a", 403),
        ("analyst", "lab-a", 403),
        ("foreign", "lab-b", 404),
    ):
        signin(env, role, tenant=tenant)
        with authorized(sensor_env) as context, pytest.raises(ApiError) as denied:
            positive_erasure.authorize(context, expiry.id, requests[0], uuid4())
        assert denied.value.status == expected

    signin(env)
    with transaction(env.engine) as held:
        lock_tenant(held, env.scope, write=True)
        with pytest.raises(OperationalError) as busy, authorized(sensor_env) as context:
            positive_erasure.authorize(context, expiry.id, requests[0], uuid4())
        assert busy.value.orig.sqlstate == "55P03"

    barrier = Barrier(2, timeout=5)

    def record(request):
        barrier.wait()
        try:
            with authorized(sensor_env) as context:
                return positive_erasure.authorize(context, expiry.id, request, uuid4())
        except ApiError as error:
            return error.code
        except OperationalError as error:
            if getattr(error.orig, "sqlstate", None) != "55P03":
                raise
            return "55P03"

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(record, requests))
    (receipt,) = (row for row in results if isinstance(row, positive_erasure.ErasureReceipt))
    (rejected,) = (row for row in results if isinstance(row, str))
    assert rejected in {"erasure_already_authorized", "55P03"}
    (competing,) = (request for request in requests if request.operation_id != receipt.id)
    with (
        authorized(sensor_env) as context,
        pytest.raises(ApiError, match="^erasure_already_authorized$"),
    ):
        positive_erasure.authorize(context, expiry.id, competing, uuid4())
    with transaction(env.engine) as session:
        row = session.get(PositiveEvidenceErasure, (env.scope.tenant_id, receipt.id))
        assert row is not None
        with pytest.raises(IntegrityError) as foreign, session.begin_nested():
            row.expiry_id = uuid4()
            session.flush()
        assert foreign.value.orig.diag.constraint_name == "fk_positive_erasure_expiry"
        audit = session.scalar(
            select(AuditEvent).where(
                AuditEvent.tenant_id == env.scope.tenant_id,
                AuditEvent.action == POSITIVE_ERASURE_ACTION,
            )
        )
        assert audit is not None and audit.id == row.audit_id
    signin(env, "foreign", tenant="lab-b")
    with authorized(sensor_env, write=False) as context, pytest.raises(ApiError) as denied:
        positive_erasure.receipt(context, receipt.id)
    assert denied.value.status == 404


def test_guarded_migration_and_tampered_phase_refusal(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    expiry = approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))
    previous = "0035_network_grouping_expiry"
    with env.engine.begin() as connection:
        command.downgrade(migration_config(connection), previous)
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == previous
    with env.engine.begin() as connection:
        command.upgrade(migration_config(connection), MIGRATION_HEAD)
    with authorized(sensor_env, write=False) as context:
        plan = positive_erasure.review(context, expiry.id)
    request = positive_erasure.ErasureAuthorization(
        confirm_erasure=True, operation_id=uuid4(), plan_sha256=plan.sha256
    )
    with authorized(sensor_env) as context:
        receipt = positive_erasure.authorize(context, expiry.id, request, uuid4())
    with pytest.raises(RuntimeError, match="erasure authority requires a recovery decision"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), previous)
    with transaction(env.engine) as session:
        assert session.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        row = session.get(PositiveEvidenceErasure, (env.scope.tenant_id, receipt.id))
        assert row is not None
        facts = row.phase_manifest
        row.phase_manifest = [*facts[:-1], facts[0]]
    with authorized(sensor_env, write=False) as context, pytest.raises(ApiError) as denied:
        positive_erasure.receipt(context, receipt.id)
    assert denied.value.code == "retention_erasure_unavailable"
    with recovery.snapshot(env.engine) as candidate:
        with pytest.raises(RecoveryBlocked, match="positive_evidence_erasure_mismatch"):
            recovery.capture_record(candidate)

    with transaction(env.engine) as session:
        row = session.get(PositiveEvidenceErasure, (env.scope.tenant_id, receipt.id))
        assert row is not None
        session.delete(row)
    with recovery.snapshot(env.engine) as candidate:
        with pytest.raises(RecoveryBlocked, match="positive_evidence_erasure_mismatch"):
            recovery.capture_record(candidate)
    with pytest.raises(RuntimeError, match="erasure authority requires a recovery decision"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), previous)
