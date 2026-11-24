"""Bounded, approved removal of non-positive DNS and passive-identity observations (ADR-0061).

An observation that any alert references as evidence is positive and is never selected here: the
query adds NOT EXISTS against `signal_alert_evidence` and the RESTRICT keys back it up. Positive
rows leave only through a signal-evidence expiry, approval and erasure.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import ColumnElement, Select, delete, select
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.dns.models import DnsObservation
from mediguard_api.errors import ApiError
from mediguard_api.identity.models import IdentityObservation, IdentityRuleEvaluation
from mediguard_api.retention.eligibility import current_policy
from mediguard_api.retention.models import DnsRetentionRun, IdentityRetentionRun
from mediguard_api.retention.schemas import SessionRetentionPreview, SessionRetentionRequest
from mediguard_api.retention.sessions import BATCH_SIZE, clock_and_cutoff
from mediguard_api.signals.models import SignalAlertEvidence

Family = Literal["dns", "identity"]
RunRow = DnsRetentionRun | IdentityRetentionRun


def _period(family: Family, policy: object) -> int | None:
    value = getattr(
        policy, "dns_observation_days" if family == "dns" else "passive_identity_days", None
    )
    return value if isinstance(value, int) else None


def _eligible(family: Family, tenant: UUID, cutoff: datetime, limit: int) -> Select[UUID]:
    if family == "dns":
        positive = (
            select(SignalAlertEvidence.id)
            .where(
                SignalAlertEvidence.tenant_id == DnsObservation.tenant_id,
                SignalAlertEvidence.dns_observation_id == DnsObservation.id,
            )
            .exists()
        )
        return (
            select(DnsObservation.id)
            .where(
                DnsObservation.tenant_id == tenant,
                DnsObservation.received_at <= cutoff,
                DnsObservation.eval_outcome != "matched",
                ~positive,
            )
            .order_by(DnsObservation.received_at, DnsObservation.id)
            .limit(limit)
        )
    evaluation = IdentityRuleEvaluation
    referenced: ColumnElement[bool] = (
        select(evaluation.id)
        .join(
            SignalAlertEvidence,
            (SignalAlertEvidence.tenant_id == evaluation.tenant_id)
            & (SignalAlertEvidence.identity_evaluation_id == evaluation.id),
        )
        .where(
            evaluation.tenant_id == IdentityObservation.tenant_id,
            evaluation.observation_id == IdentityObservation.id,
        )
        .exists()
    )
    return (
        select(IdentityObservation.id)
        .where(
            IdentityObservation.tenant_id == tenant,
            IdentityObservation.received_at <= cutoff,
            ~referenced,
        )
        .order_by(IdentityObservation.received_at, IdentityObservation.id)
        .limit(limit)
    )


def preview(context: AuthContext, family: Family) -> SessionRetentionPreview:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    policy = current_policy(session, scope)
    days = _period(family, policy)
    cutoff = None
    count = 0
    if policy is not None and days is not None:
        _, cutoff = clock_and_cutoff(context, policy.approved_at, days)
        count = len(
            session.scalars(_eligible(family, scope.tenant_id, cutoff, BATCH_SIZE + 1)).all()
        )
    return SessionRetentionPreview(
        tenant_id=scope.tenant_id,
        policy_version=policy.version if policy is not None else 0,
        cutoff_at=cutoff,
        eligible_in_next_batch=min(count, BATCH_SIZE),
        more_eligible=count > BATCH_SIZE,
    )


def receipt(context: AuthContext, family: Family, identifier: UUID) -> RunRow:
    require_admin(context)
    key = (context.identity.scope.tenant_id, identifier)
    row: RunRow | None = (
        context.session.get(DnsRetentionRun, key)
        if family == "dns"
        else context.session.get(IdentityRetentionRun, key)
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return row


def _remove(session: Session, family: Family, tenant: UUID, ids: list[UUID]) -> int:
    if not ids:
        return 0
    if family == "dns":
        removed = session.scalars(
            delete(DnsObservation)
            .where(DnsObservation.tenant_id == tenant, DnsObservation.id.in_(ids))
            .returning(DnsObservation.id)
        ).all()
    else:
        session.execute(
            delete(IdentityRuleEvaluation).where(
                IdentityRuleEvaluation.tenant_id == tenant,
                IdentityRuleEvaluation.observation_id.in_(ids),
            )
        )
        removed = session.scalars(
            delete(IdentityObservation)
            .where(IdentityObservation.tenant_id == tenant, IdentityObservation.id.in_(ids))
            .returning(IdentityObservation.id)
        ).all()
    return len(removed)


def run(
    context: AuthContext, family: Family, payload: SessionRetentionRequest, request_id: UUID
) -> RunRow:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    lock_tenant(session, scope, write=True)
    key = (scope.tenant_id, payload.operation_id)
    existing: RunRow | None = (
        session.get(DnsRetentionRun, key)
        if family == "dns"
        else session.get(IdentityRetentionRun, key)
    )
    if existing is not None:
        if (
            existing.policy_version != payload.policy_version
            or existing.approved_by != context.identity.user.id
        ):
            raise ApiError(
                409, "operation_conflict", "Retention approval conflicts with prior intent"
            )
        return existing
    policy = current_policy(session, scope)
    if policy is None or policy.version != payload.policy_version:
        raise ApiError(409, "version_conflict", "The retention policy changed; refresh and review")
    days = _period(family, policy)
    if days is None:
        raise ApiError(409, "retention_disabled", "Observation retention is disabled")
    now, cutoff = clock_and_cutoff(context, policy.approved_at, days)
    ids = list(
        session.scalars(_eligible(family, scope.tenant_id, cutoff, BATCH_SIZE).with_for_update())
    )
    fields = {
        "tenant_id": scope.tenant_id,
        "id": payload.operation_id,
        "policy_version": policy.version,
        "retention_days": days,
        "approved_by": context.identity.user.id,
        "executed_at": now,
        "cutoff_at": cutoff,
        "observations_erased": len(ids),
    }
    row: RunRow = DnsRetentionRun(**fields) if family == "dns" else IdentityRetentionRun(**fields)
    session.add(row)
    session.flush()
    if _remove(session, family, scope.tenant_id, ids) != len(ids):
        raise RuntimeError("Observation removal did not match the approved batch")
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action="retention.dns_observations_erased"
        if family == "dns"
        else "retention.identity_observations_erased",
        resource_type="dns_retention_run" if family == "dns" else "identity_retention_run",
        resource_id=row.id,
        request_id=request_id,
        metadata=AuditMetadata(reason_code="retention_approved"),
    )
    return row
