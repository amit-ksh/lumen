"""Administrator hold decisions and the closure clock for future expiry review."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field
from sqlalchemy import select

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.auth.schemas import RequestContract
from mediguard_api.errors import ApiError
from mediguard_api.investigations import service, workflow
from mediguard_api.investigations.models import InvestigationHoldRevision
from mediguard_api.investigations.registry import IncidentKind
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.schemas import RetentionView
from mediguard_api.retention.sessions import retention_now

LIMIT = 2**31 - 1


class InvestigationHoldRequest(RequestContract):
    operation_id: UUID
    expected_hold_version: int = Field(strict=True, ge=0, le=LIMIT)
    expected_investigation_version: int = Field(strict=True, ge=1, le=LIMIT)
    held: bool = Field(strict=True)


class InvestigationHoldReceipt(RetentionView):
    model_config = ConfigDict(from_attributes=True)

    tenant_id: UUID
    kind: IncidentKind
    incident_id: UUID
    version: int = Field(ge=1, le=LIMIT)
    investigation_version: int = Field(ge=1, le=LIMIT)
    actor_id: UUID
    operation_id: UUID
    held: bool
    changed_at: AwareDatetime


class InvestigationHoldView(RetentionView):
    tenant_id: UUID
    kind: IncidentKind
    incident_id: UUID
    investigation_version: int = Field(ge=1, le=LIMIT)
    status: Literal["open", "under_review", "resolved"]
    closed_at: AwareDatetime | None
    retention_age_basis_at: AwareDatetime | None
    hold_version: int = Field(ge=0, le=LIMIT)
    held: bool
    latest_change: InvestigationHoldReceipt | None


def current_hold(
    context: AuthContext, kind: IncidentKind, identifier: UUID
) -> InvestigationHoldRevision | None:
    return context.session.scalar(
        select(InvestigationHoldRevision)
        .where(
            InvestigationHoldRevision.tenant_id == context.identity.scope.tenant_id,
            InvestigationHoldRevision.kind == kind,
            InvestigationHoldRevision.incident_id == identifier,
        )
        .order_by(InvestigationHoldRevision.version.desc())
        .limit(1)
    )


def hold_view(context: AuthContext, kind: IncidentKind, identifier: UUID) -> InvestigationHoldView:
    service.deadline(context)
    item = service.load_incident(context, kind, identifier)
    workflow.checked_handle(context, kind, item)
    change = current_hold(context, kind, identifier)
    held = change.held if change else False
    closed = server_time(item.resolved_at) if item.status == "resolved" else None
    age_basis = None
    if closed is not None and not held:
        age_basis = max(closed, server_time(item.updated_at))
        if change is not None:
            age_basis = max(age_basis, server_time(change.changed_at))
    return InvestigationHoldView.model_validate(
        {
            "tenant_id": item.tenant_id,
            "kind": kind,
            "incident_id": item.id,
            "investigation_version": item.version,
            "status": item.status,
            "closed_at": closed,
            "retention_age_basis_at": age_basis,
            "hold_version": change.version if change else 0,
            "held": held,
            "latest_change": InvestigationHoldReceipt.model_validate(change) if change else None,
        }
    )


def by_operation(context: AuthContext, operation_id: UUID) -> InvestigationHoldRevision | None:
    return context.session.scalar(
        select(InvestigationHoldRevision).where(
            InvestigationHoldRevision.tenant_id == context.identity.scope.tenant_id,
            InvestigationHoldRevision.operation_id == operation_id,
        )
    )


def hold_receipt(
    context: AuthContext, kind: IncidentKind, identifier: UUID, operation_id: UUID
) -> InvestigationHoldReceipt:
    service.deadline(context)
    row = by_operation(context, operation_id)
    if row is None or row.kind != kind or row.incident_id != identifier:
        raise ApiError(404, "not_found", "Investigation hold receipt not found")
    return InvestigationHoldReceipt.model_validate(row)


def change_hold(
    context: AuthContext,
    kind: IncidentKind,
    identifier: UUID,
    payload: InvestigationHoldRequest,
    request_id: UUID,
) -> InvestigationHoldReceipt:
    service.deadline(context)
    item = workflow.owned(context, kind, identifier)
    prior = by_operation(context, payload.operation_id)
    actor = context.identity.user.id
    if prior is not None:
        if (
            prior.kind != kind
            or prior.incident_id != identifier
            or prior.actor_id != actor
            or prior.version - 1 != payload.expected_hold_version
            or prior.investigation_version != payload.expected_investigation_version
            or prior.held != payload.held
        ):
            raise ApiError(
                409, "operation_conflict", "Operation conflicts with the recorded intent"
            )
        return InvestigationHoldReceipt.model_validate(prior)
    change = current_hold(context, kind, identifier)
    version = change.version if change else 0
    if (
        item.version != payload.expected_investigation_version
        or version != payload.expected_hold_version
    ):
        raise ApiError(409, "version_conflict", "Investigation or hold changed; refresh and review")
    if payload.held == (change.held if change else False):
        raise ApiError(409, "no_change", "Investigation hold is unchanged")
    if version == LIMIT:
        raise ApiError(409, "version_exhausted", "Investigation hold version is exhausted")
    workflow.checked_handle(context, kind, item)
    now = retention_now(context, change.changed_at if change else None)
    if now < server_time(item.updated_at):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    row = InvestigationHoldRevision(
        tenant_id=item.tenant_id,
        kind=kind,
        incident_id=identifier,
        version=version + 1,
        investigation_version=item.version,
        actor_id=actor,
        changed_at=now,
        held=payload.held,
        operation_id=payload.operation_id,
    )
    context.session.add(row)
    context.session.flush()
    append_audit(
        context.session,
        context.identity.scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action="incident.retention_hold_changed",
        resource_type="investigation_retention_hold",
        resource_id=row.operation_id,
        request_id=request_id,
        metadata=AuditMetadata(fields_changed=("held", "version"), reason_code="user_requested"),
    )
    return InvestigationHoldReceipt.model_validate(row)
