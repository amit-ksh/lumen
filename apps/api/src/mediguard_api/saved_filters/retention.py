"""Explicit, owner-scoped expiry for private saved predicates."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, delete, select

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.errors import ApiError
from mediguard_api.retention.schemas import SessionRetentionRequest
from mediguard_api.retention.sessions import BATCH_SIZE, clock_and_cutoff, retention_now
from mediguard_api.saved_filters.models import (
    SavedFilter,
    SavedFilterExpiry,
    SavedFilterRetentionPolicy,
    SavedFilterRetentionRun,
)
from mediguard_api.saved_filters.schemas import (
    SavedFilterRetentionPolicyPatch,
    SavedFilterRetentionPolicyView,
    SavedFilterRetentionPreview,
)
from mediguard_api.saved_filters.service import can_filter_events


def current_policy(context: AuthContext) -> SavedFilterRetentionPolicy | None:
    policy = SavedFilterRetentionPolicy
    return context.session.scalar(
        select(policy)
        .where(
            policy.tenant_id == context.identity.scope.tenant_id,
            policy.owner_id == context.identity.user.id,
        )
        .order_by(policy.version.desc())
        .limit(1)
    )


def policy_view(
    context: AuthContext,
    policy: SavedFilterRetentionPolicy | None,
) -> SavedFilterRetentionPolicyView:
    if policy is not None:
        return SavedFilterRetentionPolicyView.model_validate(policy, from_attributes=True)
    return SavedFilterRetentionPolicyView(
        tenant_id=context.identity.scope.tenant_id,
        owner_id=context.identity.user.id,
        version=0,
        retention_days=None,
        approved_at=None,
    )


def update_policy(
    context: AuthContext,
    payload: SavedFilterRetentionPolicyPatch,
    request_id: UUID,
) -> SavedFilterRetentionPolicyView:
    previous = current_policy(context)
    version = previous.version if previous else 0
    if payload.version != version:
        raise ApiError(
            409, "version_conflict", "Saved filter retention changed; refresh and review"
        )
    if payload.retention_days == (previous.retention_days if previous else None):
        return policy_view(context, previous)
    if version == 2**31 - 1:
        raise ApiError(409, "version_limit", "Saved filter retention requires version maintenance")
    now = retention_now(context, previous.approved_at if previous else None)
    row = SavedFilterRetentionPolicy(
        tenant_id=context.identity.scope.tenant_id,
        owner_id=context.identity.user.id,
        version=version + 1,
        retention_days=payload.retention_days,
        approved_at=now,
    )
    context.session.add(row)
    context.session.flush()
    append_audit(
        context.session,
        context.identity.scope,
        actor=AuditActor(actor_type="user", user_id=row.owner_id),
        action="saved_filter.retention_policy_updated",
        resource_type="saved_filter_retention_policy",
        resource_id=row.owner_id,
        request_id=request_id,
        metadata=AuditMetadata(fields_changed=("version", "retention_days")),
    )
    return policy_view(context, row)


def eligible_ids(context: AuthContext, cutoff: datetime, limit: int) -> Select[UUID]:
    scope = context.identity.scope
    statement = select(SavedFilter.id).where(
        SavedFilter.tenant_id == scope.tenant_id,
        SavedFilter.owner_id == context.identity.user.id,
        SavedFilter.updated_at <= cutoff,
    )
    if not can_filter_events(context):
        statement = statement.where(SavedFilter.resource.in_(("alerts", "incidents")))
    return statement.order_by(SavedFilter.updated_at, SavedFilter.id).limit(limit)


def preview(context: AuthContext) -> SavedFilterRetentionPreview:
    policy = current_policy(context)
    cutoff = None
    count = 0
    if policy is not None and policy.retention_days is not None:
        _, cutoff = clock_and_cutoff(context, policy.approved_at, policy.retention_days)
        count = len(context.session.scalars(eligible_ids(context, cutoff, BATCH_SIZE + 1)).all())
    return SavedFilterRetentionPreview(
        tenant_id=context.identity.scope.tenant_id,
        owner_id=context.identity.user.id,
        policy_version=policy.version if policy else 0,
        cutoff_at=cutoff,
        eligible_in_next_batch=min(count, BATCH_SIZE),
        more_eligible=count > BATCH_SIZE,
    )


def receipt(context: AuthContext, identifier: UUID) -> SavedFilterRetentionRun:
    row = context.session.get(
        SavedFilterRetentionRun,
        (context.identity.scope.tenant_id, context.identity.user.id, identifier),
    )
    if row is None:
        raise ApiError(404, "not_found", "Saved filter retention receipt was not found")
    return row


def run(
    context: AuthContext,
    payload: SessionRetentionRequest,
    request_id: UUID,
) -> SavedFilterRetentionRun:
    session, scope = context.session, context.identity.scope
    owner_id = context.identity.user.id
    existing = session.get(
        SavedFilterRetentionRun, (scope.tenant_id, owner_id, payload.operation_id)
    )
    if existing is not None:
        if existing.policy_version != payload.policy_version:
            raise ApiError(
                409, "operation_conflict", "Retention approval conflicts with prior intent"
            )
        return existing
    policy = current_policy(context)
    if policy is None or policy.version != payload.policy_version:
        raise ApiError(
            409, "version_conflict", "Saved filter retention changed; refresh and review"
        )
    days = policy.retention_days
    if days is None:
        raise ApiError(409, "retention_disabled", "Saved filter retention is disabled")
    now, cutoff = clock_and_cutoff(context, policy.approved_at, days)

    # Browser mutations take the tenant writer lock during authentication.
    removed = session.execute(
        delete(SavedFilter)
        .where(
            SavedFilter.tenant_id == scope.tenant_id,
            SavedFilter.owner_id == owner_id,
            SavedFilter.id.in_(eligible_ids(context, cutoff, BATCH_SIZE)),
        )
        .returning(
            SavedFilter.id, SavedFilter.resource, SavedFilter.version, SavedFilter.updated_at
        )
    ).all()
    row = SavedFilterRetentionRun(
        tenant_id=scope.tenant_id,
        owner_id=owner_id,
        id=payload.operation_id,
        policy_version=policy.version,
        retention_days=days,
        executed_at=now,
        cutoff_at=cutoff,
        includes_events=can_filter_events(context),
        filters_removed=len(removed),
    )
    session.add(row)
    session.flush()
    session.add_all(
        SavedFilterExpiry(
            tenant_id=scope.tenant_id,
            owner_id=owner_id,
            filter_id=identifier,
            run_id=row.id,
            resource=resource,
            deleted_version=version,
            last_saved_at=last_saved_at,
        )
        for identifier, resource, version, last_saved_at in removed
    )
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=owner_id),
        action="saved_filter.retention_applied",
        resource_type="saved_filter_retention_run",
        resource_id=row.id,
        request_id=request_id,
        metadata=AuditMetadata(reason_code="retention_approved"),
    )
    return row
