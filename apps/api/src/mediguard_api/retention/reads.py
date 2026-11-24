"""Tenant-scoped metadata projections for the retention controls."""

from uuid import UUID

from sqlalchemy import and_, select

from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.retention.eligibility import source_eligibility
from mediguard_api.retention.models import (
    PositiveEvidenceExpirySource,
    RetentionPolicyRevision,
    RetentionRun,
)
from mediguard_api.retention.schemas import (
    RetentionCandidate,
    RetentionCandidatePage,
    RetentionCandidateQuery,
    RetentionCounts,
    RetentionEligibilityView,
    RetentionPolicyView,
    RetentionRunView,
)
from mediguard_api.sources.models import SourceCompletion, SourceSession


def policy_view(tenant: UUID, row: RetentionPolicyRevision | None) -> RetentionPolicyView:
    if row is not None:
        return RetentionPolicyView.model_validate(row, from_attributes=True)
    return RetentionPolicyView(
        tenant_id=tenant,
        version=0,
        completed_source_days=None,
        expired_session_days=None,
        revoked_credential_days=None,
        heartbeat_diagnostics_days=None,
        closed_investigation_days=None,
        positive_evidence_days=None,
        configuration_revision_days=None,
        archived_device_days=None,
        completed_source_identity_days=None,
        dns_observation_days=None,
        passive_identity_days=None,
        external_import_days=None,
        approved_at=None,
        approved_by=None,
        rationale=None,
    )


def candidates(context: AuthContext, query: RetentionCandidateQuery) -> RetentionCandidatePage:
    tenant = context.identity.scope.tenant_id
    statement = (
        select(
            SourceSession.id,
            SourceSession.fixture_id,
            SourceCompletion.completed_at,
            RetentionRun.id.label("run_id"),
        )
        .outerjoin(
            SourceCompletion,
            and_(
                SourceCompletion.tenant_id == tenant,
                SourceCompletion.source_session_id == SourceSession.id,
            ),
        )
        .outerjoin(
            RetentionRun,
            and_(
                RetentionRun.tenant_id == tenant, RetentionRun.source_session_id == SourceSession.id
            ),
        )
        .where(SourceSession.tenant_id == tenant)
        .order_by(SourceSession.id)
        .limit(query.limit + 1)
    )
    if query.after is not None:
        statement = statement.where(SourceSession.id > query.after)
    rows = context.session.execute(statement).all()
    selected = rows[: query.limit]
    return RetentionCandidatePage(
        tenant_id=tenant,
        items=tuple(
            RetentionCandidate(
                source_session_id=row.id,
                fixture_id=row.fixture_id,
                completed_at=row.completed_at,
                run_id=row.run_id,
            )
            for row in selected
        ),
        next_after=selected[-1].id if len(rows) > query.limit else None,
    )


def eligibility(context: AuthContext, identifier: UUID) -> RetentionEligibilityView:
    scope = context.identity.scope
    result = source_eligibility(context.session, scope, identifier, context.runtime.clock())
    member = (
        context.session.get(PositiveEvidenceExpirySource, (scope.tenant_id, identifier))
        if result.reason == "already_expired"
        else None
    )
    return RetentionEligibilityView(
        positive_expiry_id=member.expiry_id if member is not None else None,
        tenant_id=scope.tenant_id,
        source_session_id=result.source_session_id,
        policy_version=result.policy_version,
        reason=result.reason,
        completion_id=result.completion_id,
        source_ready_at=result.source_ready_at,
        eligible_after=result.eligible_after,
    )


def run_view(row: RetentionRun) -> RetentionRunView:
    counts = RetentionCounts.model_validate(
        {name: str(getattr(row, name)) for name in RetentionCounts.model_fields}
    )
    return RetentionRunView.model_validate(
        {
            name: getattr(row, name)
            for name in RetentionRunView.model_fields
            if name not in {"version", "counts"}
        }
        | {"version": str(row.version), "counts": counts}
    )
