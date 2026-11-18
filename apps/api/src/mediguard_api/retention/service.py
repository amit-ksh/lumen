"""Transactional administrator approvals for source retention."""

from uuid import UUID

from sqlalchemy import select

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.retention.eligibility import current_policy, server_time, source_eligibility
from mediguard_api.retention.models import RetentionPolicyRevision, RetentionRun
from mediguard_api.retention.purge import advance_version
from mediguard_api.retention.schemas import (
    RetentionPolicyPatch,
    RetentionRetry,
    RetentionRunRequest,
)
from mediguard_api.sensors.models import Sensor
from mediguard_api.sources.models import SourceSession


def update_policy(
    context: AuthContext, payload: RetentionPolicyPatch, request_id: UUID
) -> RetentionPolicyRevision | None:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    lock_tenant(session, scope, write=True)
    previous = current_policy(session, scope)
    version = previous.version if previous is not None else 0
    if payload.version != version:
        raise ApiError(409, "version_conflict", "The retention policy changed; refresh and review")
    current_days = previous.completed_source_days if previous is not None else None
    current_session_days = previous.expired_session_days if previous is not None else None
    changes = payload.model_dump(
        exclude_unset=True,
        include={
            "completed_source_days",
            "expired_session_days",
        },
    )
    days = changes.get("completed_source_days", current_days)
    session_days = changes.get("expired_session_days", current_session_days)
    fields = tuple(
        name
        for name, changed in (
            ("completed_source_days", days != current_days),
            ("expired_session_days", session_days != current_session_days),
        )
        if changed
    )
    if not fields:
        return previous
    if version == 2**31 - 1:
        raise ApiError(409, "version_limit", "Retention policy requires version maintenance")
    now = server_time(context.runtime.clock())
    if previous is not None and now < server_time(previous.approved_at):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    approved = RetentionPolicyRevision(
        tenant_id=scope.tenant_id,
        version=version + 1,
        completed_source_days=days,
        expired_session_days=session_days,
        rationale=payload.rationale,
        approved_by=context.identity.user.id,
        approved_at=now,
    )
    session.add(approved)
    session.flush()
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action="retention.policy_updated",
        resource_type="retention_policy",
        resource_id=scope.tenant_id,
        request_id=request_id,
        metadata=AuditMetadata(fields_changed=("version", *fields)),
    )
    return approved


def run_for_admin(context: AuthContext, identifier: UUID) -> RetentionRun:
    require_admin(context)
    row = context.session.get(RetentionRun, (context.identity.scope.tenant_id, identifier))
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return row


def approve_run(
    context: AuthContext, payload: RetentionRunRequest, request_id: UUID
) -> RetentionRun:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    lock_tenant(session, scope, write=True)
    existing = session.get(RetentionRun, (scope.tenant_id, payload.operation_id))
    if existing is not None:
        if (existing.source_session_id, existing.policy_version) != (
            payload.source_session_id,
            payload.policy_version,
        ):
            raise ApiError(
                409, "operation_conflict", "Retention approval conflicts with prior intent"
            )
        return existing

    # Sensor writes already hold the same tenant writer head before sensor/credential locks.
    sensor = session.scalar(
        select(Sensor.id)
        .join(
            SourceSession,
            (SourceSession.tenant_id == Sensor.tenant_id) & (SourceSession.sensor_id == Sensor.id),
        )
        .where(
            Sensor.tenant_id == scope.tenant_id,
            SourceSession.tenant_id == scope.tenant_id,
            SourceSession.id == payload.source_session_id,
        )
        .with_for_update(of=Sensor)
    )
    source_id = session.scalar(
        select(SourceSession.id)
        .where(
            SourceSession.tenant_id == scope.tenant_id,
            SourceSession.id == payload.source_session_id,
            SourceSession.sensor_id == sensor,
        )
        .with_for_update()
    )
    if source_id is None:
        raise ApiError(404, "not_found", "Resource not found")

    policy = current_policy(session, scope)
    if policy is None or policy.version != payload.policy_version:
        raise ApiError(409, "version_conflict", "The retention policy changed; refresh and review")
    if policy.completed_source_days is None:
        raise ApiError(409, "retention_disabled", "Source retention is disabled")
    now = server_time(context.runtime.clock())
    result = source_eligibility(session, scope, source_id, now, lock_work=True)
    if result.reason != "eligible":
        raise ApiError(409, result.reason, "The source is unavailable for retention approval")
    assert result.completion_id is not None
    assert result.source_ready_at is not None and result.eligible_after is not None
    row = RetentionRun(
        tenant_id=scope.tenant_id,
        id=payload.operation_id,
        source_session_id=source_id,
        completion_id=result.completion_id,
        policy_version=policy.version,
        retention_days=policy.completed_source_days,
        approved_by=context.identity.user.id,
        source_ready_at=result.source_ready_at,
        eligible_after=result.eligible_after,
        fenced_at=now,
        available_at=now,
    )
    session.add(row)
    session.flush()
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action="retention.started",
        resource_type="retention_run",
        resource_id=row.id,
        request_id=request_id,
    )
    return row


def retry_run(
    context: AuthContext, identifier: UUID, payload: RetentionRetry, request_id: UUID
) -> RetentionRun:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    lock_tenant(session, scope, write=True)
    row = session.get(
        RetentionRun, (scope.tenant_id, identifier), with_for_update=True, populate_existing=True
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    if str(row.version) != payload.expected_version:
        raise ApiError(409, "version_conflict", "The retention run changed; refresh and review")
    if row.state != "failed":
        raise ApiError(409, "retry_unavailable", "Only a failed retention run can be retried")
    now = server_time(context.runtime.clock())
    if now < max(server_time(row.fenced_at), server_time(row.available_at)):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    advance_version(row)
    row.state, row.attempts, row.available_at = "pending", 0, now
    row.error_code = None
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action="retention.retried",
        resource_type="retention_run",
        resource_id=row.id,
        request_id=request_id,
        metadata=AuditMetadata(
            fields_changed=("state", "attempts", "version", "error_code", "available_at")
        ),
    )
    return row
