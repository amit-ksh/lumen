"""Record exact, tenant-locked identity consent and verify its immutable receipt."""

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
    IDENTITY_APPROVAL_ACTION,
    IDENTITY_APPROVAL_RESOURCE,
    AuditActor,
    AuditMetadata,
    append_audit,
    hash_entry,
)
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.schemas import RequestContract
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.identity import DeviceIdentityReview, SourceIdentityReview, review
from mediguard_api.retention.identity_binding import IdentityKind
from mediguard_api.retention.models import (
    IdentityRetentionApproval,
    PositiveEvidenceErasure,
    PositiveEvidenceExpirySource,
    RetentionRun,
)
from mediguard_api.retention.positive_erasure import authorization_audit
from mediguard_api.retention.positive_erasure_progress import verify_stage
from mediguard_api.retention.schemas import RetentionDays, RetentionView

Hash = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]


class IdentityApprovalRequest(RequestContract):
    confirm_approval: Literal[True]
    operation_id: UUID
    policy_version: int = Field(strict=True, ge=1, le=2**31 - 1)
    review_sha256: Hash

    @field_validator("confirm_approval", mode="before")
    @classmethod
    def explicit_approval(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Identity retention requires explicit approval")
        return value


class IdentityApprovalReceipt(RetentionView):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    kind: IdentityKind
    identity_id: UUID
    policy_version: int = Field(ge=1, le=2**31 - 1)
    retention_days: RetentionDays
    approved_by: UUID
    review_sha256: Hash
    age_basis_at: AwareDatetime
    review_after: AwareDatetime
    approved_at: AwareDatetime


def _unavailable() -> ApiError:
    return ApiError(503, "identity_approval_unavailable", "Identity approval is unavailable")


def _audit_metadata(result: IdentityApprovalReceipt) -> AuditMetadata:
    fields = result.model_dump()
    for field in ("age_basis_at", "review_after", "approved_at"):
        fields[field] = server_time(fields[field]).isoformat(timespec="microseconds")
    encoded = json.dumps(
        ["identity-retention-approval-v1", fields],
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("ascii")
    return AuditMetadata(
        reason_code="retention_approved",
        identity_approval_sha256=sha256(encoded).hexdigest(),
    )


def _find_audit(session: Session, tenant: UUID, operation_id: UUID) -> AuditEvent | None:
    rows = session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.resource_id == operation_id,
            or_(
                AuditEvent.action == IDENTITY_APPROVAL_ACTION,
                AuditEvent.resource_type == IDENTITY_APPROVAL_RESOURCE,
            ),
        )
        .limit(2)
    ).all()
    if len(rows) > 1:
        raise _unavailable()
    return rows[0] if rows else None


def verified_receipt(
    row: IdentityRetentionApproval, audit: AuditEvent | None
) -> IdentityApprovalReceipt:
    result = IdentityApprovalReceipt.model_validate(row)
    if (
        audit is None
        or audit.id != row.audit_id
        or audit.tenant_id != row.tenant_id
        or audit.resource_id != row.id
        or audit.action != IDENTITY_APPROVAL_ACTION
        or audit.resource_type != IDENTITY_APPROVAL_RESOURCE
        or audit.actor_type != "user"
        or audit.user_actor_id != row.approved_by
        or audit.entry_hash != hash_entry(audit)
        or audit.details != _audit_metadata(result).model_dump(exclude_none=True, mode="json")
    ):
        raise _unavailable()
    return result


def receipt(context: AuthContext, operation_id: UUID) -> IdentityApprovalReceipt:
    require_admin(context)
    session, tenant = context.session, context.identity.scope.tenant_id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    row = session.get(IdentityRetentionApproval, (tenant, operation_id))
    audit = _find_audit(session, tenant, operation_id)
    if row is None:
        if audit is not None:
            raise _unavailable()
        raise ApiError(404, "not_found", "Resource not found")
    return verified_receipt(row, audit)


def _source_cleanup_complete(session: Session, tenant: UUID, identity_id: UUID) -> bool:
    ordinary = select(RetentionRun.id).where(
        RetentionRun.tenant_id == tenant,
        RetentionRun.source_session_id == identity_id,
        RetentionRun.state == "done",
    )
    if session.scalar(select(ordinary.exists())):
        return True
    member, erasure = PositiveEvidenceExpirySource, PositiveEvidenceErasure
    row = session.scalar(
        select(erasure)
        .join(
            member,
            (member.tenant_id == erasure.tenant_id) & (member.expiry_id == erasure.expiry_id),
        )
        .where(erasure.tenant_id == tenant, member.source_session_id == identity_id)
    )
    if row is None:
        return False
    stage = verify_stage(session, row, authorization_audit(session, tenant, row.id))
    return stage.journal.phase == len(stage.receipt.phase_manifest)


def _protected(session: Session, reviewed: DeviceIdentityReview | SourceIdentityReview) -> bool:
    dependencies = set(reviewed.retained_dependencies)
    if reviewed.kind == "device":
        return reviewed.state != "archived" or bool(
            dependencies & {"baseline_peer", "event_evidence", "network_alert", "network_incident"}
        )
    return (
        reviewed.state != "replay_fenced"
        or not {"completion", "source_clock"} <= dependencies
        or bool(dependencies & {"ingest_batch", "event_evidence", "evaluation_work"})
        or not _source_cleanup_complete(session, reviewed.tenant_id, reviewed.identity_id)
    )


def approve(
    context: AuthContext,
    kind: IdentityKind,
    identity_id: UUID,
    payload: IdentityApprovalRequest,
    request_id: UUID,
) -> IdentityApprovalReceipt:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    tenant, actor = scope.tenant_id, context.identity.user.id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    lock_tenant(session, scope, write=True)
    prior = session.get(IdentityRetentionApproval, (tenant, payload.operation_id))
    audit = _find_audit(session, tenant, payload.operation_id)
    if prior is not None:
        if (
            prior.kind != kind
            or prior.identity_id != identity_id
            or prior.approved_by != actor
            or prior.policy_version != payload.policy_version
            or not hmac.compare_digest(prior.review_sha256, payload.review_sha256)
        ):
            raise ApiError(409, "operation_conflict", "Approval conflicts with prior intent")
        return verified_receipt(prior, audit)
    if audit is not None:
        raise _unavailable()

    now = server_time(context.runtime.clock())
    reviewed = review(context, kind, identity_id, now=now)
    timing, bound = reviewed.timing, reviewed.binding.review_sha256
    if timing.policy_version != payload.policy_version:
        raise ApiError(409, "version_conflict", "The retention policy changed")
    if (
        timing.status != "age_reached"
        or timing.age_basis_at is None
        or timing.review_after is None
        or timing.retention_days is None
        or bound is None
        or _protected(session, reviewed)
    ):
        raise ApiError(409, "identity_not_eligible", "Identity retention is ineligible")
    if not hmac.compare_digest(bound, payload.review_sha256):
        raise ApiError(409, "review_conflict", "The identity retention review changed")
    target = (
        IdentityRetentionApproval.device_id
        if kind == "device"
        else IdentityRetentionApproval.source_session_id
    )
    if (
        session.scalar(
            select(IdentityRetentionApproval.id).where(
                IdentityRetentionApproval.tenant_id == tenant,
                target == identity_id,
                IdentityRetentionApproval.review_sha256 == bound,
            )
        )
        is not None
    ):
        raise ApiError(409, "review_already_approved", "This identity review is already approved")

    result = IdentityApprovalReceipt(
        id=payload.operation_id,
        tenant_id=tenant,
        kind=kind,
        identity_id=identity_id,
        policy_version=timing.policy_version,
        retention_days=timing.retention_days,
        approved_by=actor,
        review_sha256=bound,
        age_basis_at=timing.age_basis_at,
        review_after=timing.review_after,
        approved_at=now,
    )
    audit = append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action=IDENTITY_APPROVAL_ACTION,
        resource_type=IDENTITY_APPROVAL_RESOURCE,
        resource_id=result.id,
        request_id=request_id,
        metadata=_audit_metadata(result),
    )
    row = IdentityRetentionApproval(
        **result.model_dump(exclude={"identity_id", "retention_days"}),
        device_id=identity_id if kind == "device" else None,
        source_session_id=identity_id if kind == "source" else None,
        archived_device_days=timing.retention_days if kind == "device" else None,
        completed_source_identity_days=timing.retention_days if kind == "source" else None,
        audit_id=audit.id,
    )
    session.add(row)
    session.flush()
    return verified_receipt(row, audit)
