"""Review the clock and human closure before considering investigation expiry."""

from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, ValidationError
from sqlalchemy import and_, select

from mediguard_api.audit.models import AuditEvent
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.errors import ApiError
from mediguard_api.investigations import service
from mediguard_api.investigations.models import InvestigationHistory, InvestigationReceipt
from mediguard_api.investigations.registry import IncidentKind
from mediguard_api.investigations.retention import LIMIT, InvestigationHoldView, hold_view
from mediguard_api.investigations.workflow_schemas import HistoryView
from mediguard_api.retention.eligibility import current_policy, server_time
from mediguard_api.retention.models import RetentionPolicyRevision
from mediguard_api.retention.schemas import RetentionDays, RetentionView
from mediguard_api.retention.sessions import retention_now

ExpiryTiming = Literal[
    "not_resolved",
    "held",
    "closure_unverified",
    "policy_disabled",
    "age_not_reached",
    "age_reached",
]


class InvestigationExpiryReview(RetentionView):
    tenant_id: UUID
    kind: IncidentKind
    incident_id: UUID
    investigation_version: int = Field(ge=1, le=LIMIT)
    hold_version: int = Field(ge=0, le=LIMIT)
    policy_version: int = Field(ge=0, le=LIMIT)
    retention_days: RetentionDays | None
    closed_at: AwareDatetime | None
    retention_age_basis_at: AwareDatetime | None
    cutoff_at: AwareDatetime | None
    timing: ExpiryTiming


def verified_closure(context: AuthContext, view: InvestigationHoldView) -> bool:
    history, receipt = InvestigationHistory, InvestigationReceipt
    selected = context.session.execute(
        select(history, receipt.recorded_at, AuditEvent.details["outcome"].as_string())
        .join(
            receipt,
            and_(
                receipt.tenant_id == history.tenant_id,
                receipt.actor_id == history.actor_id,
                receipt.operation_id == history.operation_id,
                receipt.kind == history.kind,
                receipt.incident_id == history.incident_id,
                receipt.action == history.action,
                receipt.resulting_version == history.version,
            ),
        )
        .join(
            AuditEvent,
            and_(AuditEvent.tenant_id == history.tenant_id, AuditEvent.id == history.audit_id),
        )
        .where(
            history.tenant_id == context.identity.scope.tenant_id,
            history.kind == view.kind,
            history.incident_id == view.incident_id,
            history.version <= view.investigation_version,
            history.action.in_(("status_changed", "reopened")),
        )
        .order_by(history.version.desc())
        .limit(1)
    ).one_or_none()
    if selected is None:
        return False
    row, recorded_at, outcome = selected
    try:
        entry = HistoryView.model_validate(row)
    except ValidationError:
        raise service.unavailable() from None
    after, before = entry.after_state, entry.before_state
    recorded = server_time(entry.created_at)
    return (
        outcome == "success"
        and entry.action == "status_changed"
        and before is not None
        and before.version + 1 == entry.version == after.version
        and before.status in ("open", "under_review")
        and after.status == "resolved"
        and view.closed_at is not None
        and view.retention_age_basis_at is not None
        and server_time(after.resolved_at) == view.closed_at
        and recorded == server_time(recorded_at)
        and view.closed_at <= recorded <= view.retention_age_basis_at
    )


def review(context: AuthContext, kind: IncidentKind, identifier: UUID) -> InvestigationExpiryReview:
    require_admin(context)
    view = hold_view(context, kind, identifier)
    policy = current_policy(context.session, context.identity.scope)
    now = retention_now(context, policy.approved_at if policy is not None else None)
    return assess(context, view, policy, now)


def assess(
    context: AuthContext,
    view: InvestigationHoldView,
    policy: RetentionPolicyRevision | None,
    now: datetime,
) -> InvestigationExpiryReview:
    days = policy.closed_investigation_days if policy is not None else None
    cutoff = now - timedelta(days=days) if days is not None else None
    closed, basis = view.closed_at, view.retention_age_basis_at
    if (closed is not None and closed > now) or (basis is not None and basis > now):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")

    timing: ExpiryTiming
    if view.held:
        timing = "held"
    elif view.status != "resolved":
        timing = "not_resolved"
    elif not verified_closure(context, view):
        timing = "closure_unverified"
        basis = None
    elif cutoff is None:
        timing = "policy_disabled"
    elif basis is not None and basis <= cutoff:
        timing = "age_reached"
    else:
        timing = "age_not_reached"
    return InvestigationExpiryReview(
        tenant_id=view.tenant_id,
        kind=view.kind,
        incident_id=view.incident_id,
        investigation_version=view.investigation_version,
        hold_version=view.hold_version,
        policy_version=policy.version if policy is not None else 0,
        retention_days=days,
        closed_at=closed,
        retention_age_basis_at=basis,
        cutoff_at=cutoff,
        timing=timing,
    )
