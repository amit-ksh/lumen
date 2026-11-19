"""Bounded removal of historical heartbeat diagnostics, preserving receipt lineage."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, case, select, update
from sqlalchemy.orm import aliased

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.detection.gap_models import HeartbeatGapJob, SensorGapEpisode, SensorGapTimer
from mediguard_api.errors import ApiError
from mediguard_api.retention.eligibility import current_policy
from mediguard_api.retention.models import HeartbeatRetentionRun
from mediguard_api.retention.schemas import SessionRetentionPreview, SessionRetentionRequest
from mediguard_api.retention.sessions import BATCH_SIZE, clock_and_cutoff
from mediguard_api.sensors.models import Sensor, SensorHeartbeat


def finalized_history() -> ColumnElement[bool]:
    beat = SensorHeartbeat
    successor = aliased(SensorHeartbeat)
    next_sequence = case((beat.sequence < 2**63 - 1, beat.sequence + 1))
    latest = (
        select(Sensor.heartbeat_sequence)
        .where(Sensor.tenant_id == beat.tenant_id, Sensor.id == beat.sensor_id)
        .scalar_subquery()
    )
    own_job_done = (
        select(HeartbeatGapJob.id)
        .where(
            HeartbeatGapJob.tenant_id == beat.tenant_id,
            HeartbeatGapJob.heartbeat_id == beat.id,
            HeartbeatGapJob.rule_version == 1,
            HeartbeatGapJob.state == "done",
        )
        .exists()
    )
    successor_done = (
        select(HeartbeatGapJob.id)
        .select_from(successor)
        .join(
            HeartbeatGapJob,
            (HeartbeatGapJob.tenant_id == successor.tenant_id)
            & (HeartbeatGapJob.heartbeat_id == successor.id)
            & (HeartbeatGapJob.rule_version == 1),
        )
        .where(
            successor.tenant_id == beat.tenant_id,
            successor.sensor_id == beat.sensor_id,
            successor.sequence == next_sequence,
            HeartbeatGapJob.state == "done",
        )
        .exists()
    )
    timer_finished = (
        select(SensorGapTimer.id)
        .where(
            SensorGapTimer.tenant_id == beat.tenant_id,
            SensorGapTimer.sensor_id == beat.sensor_id,
            SensorGapTimer.basis_sequence == beat.sequence,
            SensorGapTimer.rule_version == 1,
            SensorGapTimer.state.in_(("done", "superseded")),
        )
        .exists()
    )
    pinned = (
        select(SensorGapEpisode.id)
        .where(
            SensorGapEpisode.tenant_id == beat.tenant_id,
            SensorGapEpisode.sensor_id == beat.sensor_id,
            SensorGapEpisode.basis_sequence.in_((beat.sequence - 1, beat.sequence)),
        )
        .exists()
    )
    return and_(beat.sequence < latest, own_job_done, successor_done, timer_finished, ~pinned)


def eligible_ids(tenant_id: UUID, cutoff: datetime, limit: int) -> Select[UUID]:
    beat = SensorHeartbeat
    return (
        select(beat.id)
        .where(
            beat.tenant_id == tenant_id,
            beat.received_at <= cutoff,
            beat.diagnostic_erasure_run_id.is_(None),
            finalized_history(),
        )
        .order_by(beat.received_at, beat.id)
        .limit(limit)
    )


def preview(context: AuthContext) -> SessionRetentionPreview:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    policy = current_policy(session, scope)
    cutoff = None
    count = 0
    if policy is not None and policy.heartbeat_diagnostics_days is not None:
        _, cutoff = clock_and_cutoff(context, policy.approved_at, policy.heartbeat_diagnostics_days)
        count = len(session.scalars(eligible_ids(scope.tenant_id, cutoff, BATCH_SIZE + 1)).all())
    return SessionRetentionPreview(
        tenant_id=scope.tenant_id,
        policy_version=policy.version if policy is not None else 0,
        cutoff_at=cutoff,
        eligible_in_next_batch=min(count, BATCH_SIZE),
        more_eligible=count > BATCH_SIZE,
    )


def receipt(context: AuthContext, identifier: UUID) -> HeartbeatRetentionRun:
    require_admin(context)
    row = context.session.get(HeartbeatRetentionRun, (context.identity.scope.tenant_id, identifier))
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return row


def run(
    context: AuthContext, payload: SessionRetentionRequest, request_id: UUID
) -> HeartbeatRetentionRun:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    lock_tenant(session, scope, write=True)
    existing = session.get(HeartbeatRetentionRun, (scope.tenant_id, payload.operation_id))
    if existing is not None:
        if existing.policy_version != payload.policy_version:
            raise ApiError(
                409, "operation_conflict", "Retention approval conflicts with prior intent"
            )
        return existing
    policy = current_policy(session, scope)
    if policy is None or policy.version != payload.policy_version:
        raise ApiError(409, "version_conflict", "The retention policy changed; refresh and review")
    days = policy.heartbeat_diagnostics_days
    if days is None:
        raise ApiError(409, "retention_disabled", "Heartbeat diagnostic retention is disabled")
    now, cutoff = clock_and_cutoff(context, policy.approved_at, days)

    # Sensor contact and SYS-001 consequences acquire this same tenant writer lock.
    # Lease claims can only touch unfinished work, which is ineligible.
    identifiers = session.scalars(
        eligible_ids(scope.tenant_id, cutoff, BATCH_SIZE).with_for_update()
    ).all()
    row = HeartbeatRetentionRun(
        tenant_id=scope.tenant_id,
        id=payload.operation_id,
        policy_version=policy.version,
        retention_days=days,
        approved_by=context.identity.user.id,
        executed_at=now,
        cutoff_at=cutoff,
        diagnostics_erased=len(identifiers),
    )
    session.add(row)
    session.flush()
    if identifiers:
        erased = session.scalars(
            update(SensorHeartbeat)
            .where(
                SensorHeartbeat.tenant_id == scope.tenant_id,
                SensorHeartbeat.id.in_(identifiers),
                SensorHeartbeat.received_at <= cutoff,
                SensorHeartbeat.diagnostic_erasure_run_id.is_(None),
            )
            .values(
                forwarder_version=None,
                zeek_version=None,
                reported_capture_state=None,
                capture_drops=None,
                pending_records=None,
                diagnostic_erasure_run_id=row.id,
            )
            .returning(SensorHeartbeat.id)
        ).all()
        if set(erased) != set(identifiers):
            raise RuntimeError("Heartbeat diagnostic removal did not match the approved batch")
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action="retention.heartbeat_diagnostics_erased",
        resource_type="heartbeat_retention_run",
        resource_id=row.id,
        request_id=request_id,
        metadata=AuditMetadata(reason_code="retention_approved"),
    )
    return row
