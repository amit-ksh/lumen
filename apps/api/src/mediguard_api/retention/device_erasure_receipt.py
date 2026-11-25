"""Verify a retained device header, original approval and exact removal audit."""

from hmac import compare_digest
from uuid import UUID

from pydantic import AwareDatetime, Field, ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    DEVICE_ERASURE_ACTION,
    DEVICE_ERASURE_RESOURCE,
    AuditMetadata,
    hash_entry,
)
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import Device
from mediguard_api.retention.configuration import configuration_fingerprint
from mediguard_api.retention.identity_approval import (
    Hash,
    IdentityApprovalReceipt,
    verified_receipt,
)
from mediguard_api.retention.identity_erasure import (
    DEVICE_CLEAR_FIELDS,
    DEVICE_PRESERVED_FIELDS,
    plan_fingerprint,
)
from mediguard_api.retention.models import DeviceErasure, IdentityRetentionApproval
from mediguard_api.retention.schemas import RetentionView


class DeviceErasureReceipt(RetentionView):
    id: UUID
    tenant_id: UUID
    approval_id: UUID
    device_id: UUID
    device_version: int = Field(ge=1, le=2**31 - 1)
    archived_at: AwareDatetime
    actor_id: UUID
    erased_at: AwareDatetime
    plan_sha256: Hash


def unavailable() -> ApiError:
    return ApiError(503, "device_erasure_unavailable", "Device erasure receipt is unavailable")


def header_facts(device: Device) -> tuple[object, ...]:
    return tuple(getattr(device, field) for field in DEVICE_PRESERVED_FIELDS)


def audit_metadata(
    result: DeviceErasureReceipt,
    approval: IdentityApprovalReceipt,
    device_sha256: str,
    header: tuple[object, ...],
) -> AuditMetadata:
    return AuditMetadata(
        reason_code="retention_approved",
        device_erasure_sha256=configuration_fingerprint(
            (
                "device-retention-erasure-v1",
                result.model_dump(),
                approval.model_dump(),
                device_sha256,
                header,
            )
        ),
    )


def find_audit(session: Session, tenant: UUID, operation_id: UUID) -> AuditEvent | None:
    rows = session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.resource_id == operation_id,
            or_(
                AuditEvent.action == DEVICE_ERASURE_ACTION,
                AuditEvent.resource_type == DEVICE_ERASURE_RESOURCE,
            ),
        )
        .limit(2)
    ).all()
    if len(rows) > 1:
        raise unavailable()
    return rows[0] if rows else None


def verified_erasure(
    session: Session, row: DeviceErasure, audit: AuditEvent | None
) -> DeviceErasureReceipt:
    tenant = row.tenant_id
    original = session.execute(
        select(IdentityRetentionApproval, AuditEvent)
        .join(
            AuditEvent,
            (AuditEvent.tenant_id == tenant)
            & (AuditEvent.id == IdentityRetentionApproval.audit_id),
        )
        .where(
            IdentityRetentionApproval.tenant_id == tenant,
            IdentityRetentionApproval.id == row.approval_id,
        )
    ).one_or_none()
    if original is None:
        raise unavailable()
    approval_row, approval_audit = original
    header = session.scalar(
        select(Device)
        .where(Device.tenant_id == tenant, Device.id == row.device_id, Device.erasure_id == row.id)
        .execution_options(populate_existing=True)
    )
    if (
        header is None
        or header.archived_at is None
        or any(getattr(header, field) is not None for field in DEVICE_CLEAR_FIELDS)
        or not header.created_at <= header.archived_at <= header.updated_at <= row.erased_at
        or audit is None
        or audit.id != row.audit_id
        or audit.tenant_id != tenant
        or audit.resource_id != row.id
        or audit.action != DEVICE_ERASURE_ACTION
        or audit.resource_type != DEVICE_ERASURE_RESOURCE
        or audit.actor_type != "user"
        or audit.user_actor_id != row.actor_id
        or audit.sequence <= approval_audit.sequence
        or audit.entry_hash != hash_entry(audit)
    ):
        raise unavailable()
    try:
        approved = verified_receipt(approval_row, approval_audit)
        result = DeviceErasureReceipt(
            id=row.id,
            tenant_id=tenant,
            approval_id=row.approval_id,
            device_id=row.device_id,
            device_version=header.version,
            archived_at=header.archived_at,
            actor_id=row.actor_id,
            erased_at=row.erased_at,
            plan_sha256=row.plan_sha256,
        )
    except (ValidationError, ApiError):
        raise unavailable() from None
    if (
        approved.kind != "device"
        or approved.identity_id != row.device_id
        or approved.age_basis_at != header.archived_at
        or approved.approved_at > row.erased_at
        or not compare_digest(plan_fingerprint(approved), row.plan_sha256)
        or audit.details
        != audit_metadata(result, approved, row.device_sha256, header_facts(header)).model_dump(
            exclude_none=True, mode="json"
        )
    ):
        raise unavailable()
    return result
