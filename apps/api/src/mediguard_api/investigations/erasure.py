"""Apply a single reviewed retirement in the administrator's transaction."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field, field_validator
from sqlalchemy import String, case, cast, delete, func, literal_column, null, or_, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.sql import ColumnElement

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    INVESTIGATION_ERASURE_ACTION,
    INVESTIGATION_ERASURE_RESOURCE,
    AuditActor,
    AuditMetadata,
    append_audit,
)
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.schemas import RequestContract
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.events.schemas import Time
from mediguard_api.investigations import expiry, service, workflow
from mediguard_api.investigations.models import (
    InvestigationHandle,
    InvestigationHistory,
    InvestigationNote,
    InvestigationReceipt,
    InvestigationRetirement,
    ManualIncident,
    ManualIncidentAlert,
)
from mediguard_api.investigations.registry import IncidentKind
from mediguard_api.investigations.retention import LIMIT, hold_view
from mediguard_api.retention.eligibility import current_policy, server_time
from mediguard_api.retention.schemas import RetentionDays, RetentionView
from mediguard_api.retention.sessions import retention_now

RETIRED_REASON = "Investigation content retired"
RETIRED_TITLE = "Retired investigation"
RETIRED_ACTOR = "Retired actor"
RETIRED_INTENT = "0" * 64


class RetirementRequest(RequestContract):
    confirm_content_retirement: Literal[True]
    operation_id: UUID
    policy_version: int = Field(strict=True, ge=1, le=LIMIT)
    investigation_version: int = Field(strict=True, ge=1, le=LIMIT)
    hold_version: int = Field(strict=True, ge=0, le=LIMIT)
    age_basis_at: Time

    @field_validator("confirm_content_retirement", mode="before")
    @classmethod
    def explicit_approval(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Content retirement requires explicit confirmation")
        return value

    @field_validator("age_basis_at")
    @classmethod
    def normalize_basis(cls, value: datetime) -> datetime:
        try:
            return value.astimezone(UTC)
        except OverflowError:
            raise ValueError("Review clock is outside the supported UTC range") from None


class RetirementReceipt(RetentionView):
    model_config = ConfigDict(from_attributes=True)

    tenant_id: UUID
    kind: IncidentKind
    incident_id: UUID
    operation_id: UUID
    policy_version: int = Field(ge=1, le=LIMIT)
    retention_days: RetentionDays
    approved_by: UUID
    investigation_version: int = Field(ge=1, le=LIMIT)
    hold_version: int = Field(ge=0, le=LIMIT)
    age_basis_at: AwareDatetime
    retired_at: AwareDatetime


def binding_digest(row: InvestigationRetirement) -> str:
    data = [
        "investigation_retirement_v1",
        str(row.tenant_id),
        row.kind,
        str(row.incident_id),
        str(row.operation_id),
        row.policy_version,
        row.retention_days,
        str(row.approved_by),
        row.investigation_version,
        row.hold_version,
        server_time(row.age_basis_at).isoformat(timespec="microseconds"),
        server_time(row.retired_at).isoformat(timespec="microseconds"),
    ]
    return sha256(
        json.dumps(data, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    ).hexdigest()


def erasure_audit(context: AuthContext, operation_id: UUID) -> AuditEvent | None:
    rows = context.session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == context.identity.scope.tenant_id,
            AuditEvent.resource_id == operation_id,
            or_(
                AuditEvent.action == INVESTIGATION_ERASURE_ACTION,
                AuditEvent.resource_type == INVESTIGATION_ERASURE_RESOURCE,
            ),
        )
        .limit(2)
    ).all()
    if len(rows) > 1:
        raise service.unavailable()
    return rows[0] if rows else None


def audit_binding(row: InvestigationRetirement) -> AuditMetadata:
    return AuditMetadata(
        reason_code="retention_approved",
        investigation_retirement_sha256=binding_digest(row),
    )


def matching_audit(row: InvestigationRetirement, audit: AuditEvent) -> bool:
    return (
        audit.tenant_id == row.tenant_id
        and audit.user_actor_id == row.approved_by
        and audit.actor_type == "user"
        and audit.action == INVESTIGATION_ERASURE_ACTION
        and audit.resource_type == INVESTIGATION_ERASURE_RESOURCE
        and audit.resource_id == row.operation_id
        and audit.details == audit_binding(row).model_dump(mode="json", exclude_none=True)
    )


def by_operation(context: AuthContext, operation_id: UUID) -> InvestigationRetirement | None:
    return context.session.scalar(
        select(InvestigationRetirement).where(
            InvestigationRetirement.tenant_id == context.identity.scope.tenant_id,
            InvestigationRetirement.operation_id == operation_id,
        )
    )


def verified_receipt(row: InvestigationRetirement, audit: AuditEvent | None) -> RetirementReceipt:
    if audit is None or not matching_audit(row, audit):
        raise service.unavailable()
    return RetirementReceipt.model_validate(row)


def retirement_receipt(
    context: AuthContext, kind: IncidentKind, identifier: UUID, operation_id: UUID
) -> RetirementReceipt:
    require_admin(context)
    service.deadline(context)
    row = by_operation(context, operation_id)
    if row is None:
        if erasure_audit(context, operation_id) is not None:
            raise service.unavailable()
    elif row.kind == kind and row.incident_id == identifier:
        return verified_receipt(row, erasure_audit(context, operation_id))
    raise ApiError(404, "not_found", "Investigation retirement receipt not found")


def retained_state(
    column: InstrumentedAttribute[dict[str, object]]
    | InstrumentedAttribute[dict[str, object] | None],
) -> ColumnElement[dict[str, object]]:
    return func.jsonb_build_object(
        literal_column("'status'"),
        column["status"],
        literal_column("'version'"),
        column["version"],
        literal_column("'resolved_at'"),
        column["resolved_at"],
        literal_column("'assigned_user_id'"),
        null(),
        literal_column("'resolution_reason'"),
        case((column["status"].as_string() == "resolved", cast(RETIRED_REASON, String))),
        type_=JSONB,
    )


def retire(
    context: AuthContext,
    kind: IncidentKind,
    identifier: UUID,
    payload: RetirementRequest,
    request_id: UUID,
) -> RetirementReceipt:
    require_admin(context)
    service.deadline(context)
    session, scope = context.session, context.identity.scope
    tenant, actor = scope.tenant_id, context.identity.user.id
    lock_tenant(session, scope, write=True)
    prior = by_operation(context, payload.operation_id)
    audit = erasure_audit(context, payload.operation_id)
    if prior is not None:
        if (
            prior.kind != kind
            or prior.incident_id != identifier
            or prior.approved_by != actor
            or prior.policy_version != payload.policy_version
            or prior.investigation_version != payload.investigation_version
            or prior.hold_version != payload.hold_version
            or server_time(prior.age_basis_at) != payload.age_basis_at
        ):
            raise ApiError(409, "operation_conflict", "Retirement conflicts with prior approval")
        return verified_receipt(prior, audit)
    if audit is not None:
        raise service.unavailable()

    item = workflow.owned(context, kind, identifier)
    view = hold_view(context, kind, identifier)
    policy = current_policy(session, scope)
    now = retention_now(context, policy.approved_at if policy is not None else None)
    reviewed = expiry.assess(context, view, policy, now)
    if (
        reviewed.policy_version != payload.policy_version
        or reviewed.investigation_version != payload.investigation_version
        or reviewed.hold_version != payload.hold_version
        or reviewed.retention_age_basis_at != payload.age_basis_at
    ):
        raise ApiError(409, "version_conflict", "Investigation or retention policy changed")
    if reviewed.timing != "age_reached" or reviewed.retention_days is None:
        raise ApiError(409, "investigation_not_eligible", "Investigation is ineligible for expiry")

    marker = InvestigationRetirement(
        tenant_id=tenant,
        kind=kind,
        incident_id=identifier,
        operation_id=payload.operation_id,
        policy_version=reviewed.policy_version,
        retention_days=reviewed.retention_days,
        approved_by=actor,
        investigation_version=reviewed.investigation_version,
        hold_version=reviewed.hold_version,
        age_basis_at=reviewed.retention_age_basis_at,
        retired_at=now,
    )
    session.add(marker)
    session.flush()

    note = InvestigationNote
    history = InvestigationHistory
    receipt = InvestigationReceipt
    handle = InvestigationHandle
    session.execute(
        delete(note).where(
            note.tenant_id == tenant, note.kind == kind, note.incident_id == identifier
        )
    )
    session.execute(
        update(history)
        .where(history.tenant_id == tenant, history.kind == kind, history.incident_id == identifier)
        .values(
            actor_name=RETIRED_ACTOR,
            rationale=RETIRED_REASON,
            before_state=case(
                (history.before_state.is_(None), None),
                else_=retained_state(history.before_state),
            ),
            after_state=retained_state(history.after_state),
        )
    )
    session.execute(
        update(receipt)
        .where(receipt.tenant_id == tenant, receipt.kind == kind, receipt.incident_id == identifier)
        .values(intent_digest=RETIRED_INTENT)
    )
    session.execute(
        update(handle)
        .where(handle.tenant_id == tenant, handle.kind == kind, handle.id == identifier)
        .values(initial_state=retained_state(handle.initial_state))
    )
    item.resolution_reason = RETIRED_REASON
    item.assigned_user_id = None
    if isinstance(item, ManualIncident):
        session.execute(
            delete(ManualIncidentAlert).where(
                ManualIncidentAlert.tenant_id == tenant, ManualIncidentAlert.case_id == identifier
            )
        )
        item.title = RETIRED_TITLE
        item.summary = RETIRED_REASON
        item.alert_count = 0
        item.severity_max = None

    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action=INVESTIGATION_ERASURE_ACTION,
        resource_type=INVESTIGATION_ERASURE_RESOURCE,
        resource_id=marker.operation_id,
        request_id=request_id,
        metadata=audit_binding(marker),
    )
    return RetirementReceipt.model_validate(marker)
