"""Preview and explicitly remove expired browser authority in bounded batches."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import Select, delete, func, select

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.models import BrowserSession
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.retention.eligibility import current_policy, server_time
from mediguard_api.retention.models import SessionRetentionRun
from mediguard_api.retention.schemas import SessionRetentionPreview, SessionRetentionRequest

BATCH_SIZE = 100


def eligible_ids(tenant_id: UUID, cutoff: datetime, limit: int) -> Select[UUID]:
    # PostgreSQL GREATEST ignores NULL revocation and matches the retention index.
    inactive_at = func.greatest(BrowserSession.expires_at, BrowserSession.revoked_at)
    return (
        select(BrowserSession.id)
        .where(BrowserSession.tenant_id == tenant_id, inactive_at <= cutoff)
        .order_by(inactive_at, BrowserSession.id)
        .limit(limit)
    )


def retention_now(context: AuthContext, approved_at: datetime | None = None) -> datetime:
    now = server_time(context.runtime.clock())
    start = server_time(context.identity.record.created_at)
    if now < start or (approved_at is not None and now < server_time(approved_at)):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    if now >= server_time(context.identity.record.expires_at):
        raise ApiError(401, "unauthenticated", "Authentication required")
    return now


def clock_and_cutoff(
    context: AuthContext, approved_at: datetime, days: int
) -> tuple[datetime, datetime]:
    now = retention_now(context, approved_at)
    return now, now - timedelta(days=days)


def preview(context: AuthContext) -> SessionRetentionPreview:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    policy = current_policy(session, scope)
    cutoff = None
    count = 0
    if policy is not None and policy.expired_session_days is not None:
        _, cutoff = clock_and_cutoff(context, policy.approved_at, policy.expired_session_days)
        count = len(session.scalars(eligible_ids(scope.tenant_id, cutoff, BATCH_SIZE + 1)).all())
    return SessionRetentionPreview(
        tenant_id=scope.tenant_id,
        policy_version=policy.version if policy is not None else 0,
        cutoff_at=cutoff,
        eligible_in_next_batch=min(count, BATCH_SIZE),
        more_eligible=count > BATCH_SIZE,
    )


def receipt(context: AuthContext, identifier: UUID) -> SessionRetentionRun:
    require_admin(context)
    row = context.session.get(SessionRetentionRun, (context.identity.scope.tenant_id, identifier))
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return row


def run(
    context: AuthContext, payload: SessionRetentionRequest, request_id: UUID
) -> SessionRetentionRun:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    lock_tenant(session, scope, write=True)
    existing = session.get(SessionRetentionRun, (scope.tenant_id, payload.operation_id))
    if existing is not None:
        if existing.policy_version != payload.policy_version:
            raise ApiError(
                409, "operation_conflict", "Retention approval conflicts with prior intent"
            )
        return existing

    policy = current_policy(session, scope)
    if policy is None or policy.version != payload.policy_version:
        raise ApiError(409, "version_conflict", "The retention policy changed; refresh and review")
    days = policy.expired_session_days
    if days is None:
        raise ApiError(409, "retention_disabled", "Browser session retention is disabled")
    now, cutoff = clock_and_cutoff(context, policy.approved_at, days)
    removed = session.scalars(
        delete(BrowserSession)
        .where(
            BrowserSession.tenant_id == scope.tenant_id,
            BrowserSession.id.in_(eligible_ids(scope.tenant_id, cutoff, BATCH_SIZE)),
        )
        .returning(BrowserSession.id)
    ).all()

    row = SessionRetentionRun(
        tenant_id=scope.tenant_id,
        id=payload.operation_id,
        policy_version=policy.version,
        retention_days=days,
        approved_by=context.identity.user.id,
        executed_at=now,
        cutoff_at=cutoff,
        sessions_removed=len(removed),
    )
    session.add(row)
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action="retention.sessions_removed",
        resource_type="session_retention_run",
        resource_id=row.id,
        request_id=request_id,
        metadata=AuditMetadata(reason_code="retention_approved"),
    )
    return row
