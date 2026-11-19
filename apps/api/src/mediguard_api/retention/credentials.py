"""Bounded removal of obsolete proof material, preserving credential lineage."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, select, update

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.retention.eligibility import current_policy
from mediguard_api.retention.models import CredentialRetentionRun
from mediguard_api.retention.schemas import SessionRetentionPreview, SessionRetentionRequest
from mediguard_api.retention.sessions import BATCH_SIZE, clock_and_cutoff
from mediguard_api.sensors.models import SensorCredential


def eligible_ids(tenant_id: UUID, cutoff: datetime, limit: int) -> Select[UUID]:
    return (
        select(SensorCredential.id)
        .where(
            SensorCredential.tenant_id == tenant_id,
            SensorCredential.revoked_at <= cutoff,
            SensorCredential.proof_erasure_run_id.is_(None),
        )
        .order_by(SensorCredential.revoked_at, SensorCredential.id)
        .limit(limit)
    )


def preview(context: AuthContext) -> SessionRetentionPreview:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    policy = current_policy(session, scope)
    cutoff = None
    count = 0
    if policy is not None and policy.revoked_credential_days is not None:
        _, cutoff = clock_and_cutoff(context, policy.approved_at, policy.revoked_credential_days)
        count = len(session.scalars(eligible_ids(scope.tenant_id, cutoff, BATCH_SIZE + 1)).all())
    return SessionRetentionPreview(
        tenant_id=scope.tenant_id,
        policy_version=policy.version if policy is not None else 0,
        cutoff_at=cutoff,
        eligible_in_next_batch=min(count, BATCH_SIZE),
        more_eligible=count > BATCH_SIZE,
    )


def receipt(context: AuthContext, identifier: UUID) -> CredentialRetentionRun:
    require_admin(context)
    row = context.session.get(
        CredentialRetentionRun, (context.identity.scope.tenant_id, identifier)
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return row


def run(
    context: AuthContext, payload: SessionRetentionRequest, request_id: UUID
) -> CredentialRetentionRun:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    lock_tenant(session, scope, write=True)
    existing = session.get(CredentialRetentionRun, (scope.tenant_id, payload.operation_id))
    if existing is not None:
        if existing.policy_version != payload.policy_version:
            raise ApiError(
                409, "operation_conflict", "Retention approval conflicts with prior intent"
            )
        return existing
    policy = current_policy(session, scope)
    if policy is None or policy.version != payload.policy_version:
        raise ApiError(409, "version_conflict", "The retention policy changed; refresh and review")
    days = policy.revoked_credential_days
    if days is None:
        raise ApiError(409, "retention_disabled", "Sensor credential retention is disabled")
    now, cutoff = clock_and_cutoff(context, policy.approved_at, days)

    identifiers = session.scalars(
        eligible_ids(scope.tenant_id, cutoff, BATCH_SIZE).with_for_update()
    ).all()
    row = CredentialRetentionRun(
        tenant_id=scope.tenant_id,
        id=payload.operation_id,
        policy_version=policy.version,
        retention_days=days,
        approved_by=context.identity.user.id,
        executed_at=now,
        cutoff_at=cutoff,
        proofs_erased=len(identifiers),
    )
    session.add(row)
    session.flush()
    if identifiers:
        erased = session.scalars(
            update(SensorCredential)
            .where(
                SensorCredential.tenant_id == scope.tenant_id,
                SensorCredential.id.in_(identifiers),
                SensorCredential.revoked_at <= cutoff,
                SensorCredential.proof_erasure_run_id.is_(None),
            )
            .values(token_hash=None, key_id=None, proof_erasure_run_id=row.id)
            .returning(SensorCredential.id)
        ).all()
        if set(erased) != set(identifiers):
            raise RuntimeError("Credential proof removal did not match the approved batch")
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action="retention.credential_proofs_erased",
        resource_type="credential_retention_run",
        resource_id=row.id,
        request_id=request_id,
        metadata=AuditMetadata(reason_code="retention_approved"),
    )
    return row
