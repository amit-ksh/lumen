"""Record an exact administrator decision and verify its durable receipt."""

import hmac
import json
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field, field_validator
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    CONFIGURATION_APPROVAL_ACTION,
    CONFIGURATION_APPROVAL_RESOURCE,
    AuditActor,
    AuditMetadata,
    append_audit,
    hash_entry,
)
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.schemas import RequestContract
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.retention.configuration import ConfigurationKind, review
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.models import ConfigurationRetentionApproval
from mediguard_api.retention.schemas import RetentionDays, RetentionView

Hash = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]


class ConfigurationApprovalRequest(RequestContract):
    confirm_approval: Literal[True]
    operation_id: UUID
    policy_version: int = Field(strict=True, ge=1, le=2**31 - 1)
    review_sha256: Hash

    @field_validator("confirm_approval", mode="before")
    @classmethod
    def explicit_approval(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Configuration retention requires explicit approval")
        return value


class ConfigurationApprovalReceipt(RetentionView):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    kind: ConfigurationKind
    parent_id: UUID
    revision_id: UUID
    published_version: int = Field(ge=2, le=2**31 - 1)
    policy_version: int = Field(ge=1, le=2**31 - 1)
    retention_days: RetentionDays
    approved_by: UUID
    review_sha256: Hash
    age_basis_at: AwareDatetime
    review_after: AwareDatetime
    approved_at: AwareDatetime


def _unavailable() -> ApiError:
    return ApiError(
        503, "configuration_approval_unavailable", "Configuration approval is unavailable"
    )


def _audit_metadata(result: ConfigurationApprovalReceipt) -> AuditMetadata:
    fields = result.model_dump()
    for field in ("age_basis_at", "review_after", "approved_at"):
        fields[field] = server_time(fields[field]).isoformat(timespec="microseconds")
    encoded = json.dumps(
        ["configuration-retention-approval-v1", fields],
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("ascii")
    return AuditMetadata(
        reason_code="retention_approved",
        configuration_approval_sha256=sha256(encoded).hexdigest(),
    )


def _find_audit(session: Session, tenant: UUID, operation_id: UUID) -> AuditEvent | None:
    rows = session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.resource_id == operation_id,
            or_(
                AuditEvent.action == CONFIGURATION_APPROVAL_ACTION,
                AuditEvent.resource_type == CONFIGURATION_APPROVAL_RESOURCE,
            ),
        )
        .limit(2)
    ).all()
    if len(rows) > 1:
        raise _unavailable()
    return rows[0] if rows else None


def verified_receipt(
    row: ConfigurationRetentionApproval, audit: AuditEvent | None
) -> ConfigurationApprovalReceipt:
    result = ConfigurationApprovalReceipt.model_validate(row)
    if (
        audit is None
        or audit.id != row.audit_id
        or audit.tenant_id != row.tenant_id
        or audit.resource_id != row.id
        or audit.action != CONFIGURATION_APPROVAL_ACTION
        or audit.resource_type != CONFIGURATION_APPROVAL_RESOURCE
        or audit.actor_type != "user"
        or audit.user_actor_id != row.approved_by
        or audit.entry_hash != hash_entry(audit)
        or audit.details != _audit_metadata(result).model_dump(exclude_none=True, mode="json")
    ):
        raise _unavailable()
    return result


def receipt(context: AuthContext, operation_id: UUID) -> ConfigurationApprovalReceipt:
    require_admin(context)
    session, tenant = context.session, context.identity.scope.tenant_id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    row = session.get(ConfigurationRetentionApproval, (tenant, operation_id))
    audit = _find_audit(session, tenant, operation_id)
    if row is None:
        if audit is not None:
            raise _unavailable()
        raise ApiError(404, "not_found", "Resource not found")
    return verified_receipt(row, audit)


def approve(
    context: AuthContext,
    kind: ConfigurationKind,
    revision_id: UUID,
    payload: ConfigurationApprovalRequest,
    request_id: UUID,
) -> ConfigurationApprovalReceipt:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    tenant, actor = scope.tenant_id, context.identity.user.id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    lock_tenant(session, scope, write=True)

    prior = session.get(ConfigurationRetentionApproval, (tenant, payload.operation_id))
    audit = _find_audit(session, tenant, payload.operation_id)
    if prior is not None:
        if (
            prior.kind != kind
            or prior.revision_id != revision_id
            or prior.approved_by != actor
            or prior.policy_version != payload.policy_version
            or not hmac.compare_digest(prior.review_sha256, payload.review_sha256)
        ):
            raise ApiError(409, "operation_conflict", "Approval conflicts with prior intent")
        return verified_receipt(prior, audit)
    if audit is not None:
        raise _unavailable()

    now = server_time(context.runtime.clock())
    reviewed = review(context, kind, revision_id, now=now)
    timing = reviewed.timing
    if timing.policy_version != payload.policy_version:
        raise ApiError(409, "version_conflict", "The retention policy changed")
    if (
        timing.status != "age_reached"
        or timing.age_basis_at is None
        or timing.review_after is None
        or timing.retention_days is None
        or timing.review_sha256 is None
    ):
        raise ApiError(409, "configuration_not_eligible", "Configuration retention is ineligible")
    if not hmac.compare_digest(timing.review_sha256, payload.review_sha256):
        raise ApiError(409, "review_conflict", "The configuration retention review changed")
    column = (
        ConfigurationRetentionApproval.baseline_revision_id
        if kind == "baseline"
        else ConfigurationRetentionApproval.mapping_revision_id
    )
    if (
        session.scalar(
            select(ConfigurationRetentionApproval.id).where(
                ConfigurationRetentionApproval.tenant_id == tenant,
                column == revision_id,
                ConfigurationRetentionApproval.review_sha256 == timing.review_sha256,
            )
        )
        is not None
    ):
        raise ApiError(
            409, "review_already_approved", "This configuration review is already approved"
        )

    result = ConfigurationApprovalReceipt(
        id=payload.operation_id,
        tenant_id=tenant,
        kind=kind,
        parent_id=reviewed.parent_id,
        revision_id=revision_id,
        published_version=reviewed.published_version,
        policy_version=timing.policy_version,
        retention_days=timing.retention_days,
        approved_by=actor,
        review_sha256=timing.review_sha256,
        age_basis_at=timing.age_basis_at,
        review_after=timing.review_after,
        approved_at=now,
    )
    audit = append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action=CONFIGURATION_APPROVAL_ACTION,
        resource_type=CONFIGURATION_APPROVAL_RESOURCE,
        resource_id=result.id,
        request_id=request_id,
        metadata=_audit_metadata(result),
    )
    row = ConfigurationRetentionApproval(
        **result.model_dump(exclude={"revision_id"}),
        baseline_revision_id=revision_id if kind == "baseline" else None,
        mapping_revision_id=revision_id if kind == "mapping" else None,
        audit_id=audit.id,
    )
    session.add(row)
    session.flush()
    return verified_receipt(row, audit)
