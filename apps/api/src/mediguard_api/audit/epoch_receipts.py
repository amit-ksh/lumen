"""Verify immutable audit epoch receipts against their original local chain anchor."""

from datetime import UTC, timedelta
from uuid import UUID

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from mediguard_api.audit.epoch_models import AuditEpochSeal
from mediguard_api.audit.epoch_schemas import AuditEpochSealReceipt
from mediguard_api.audit.epochs import age_prefix, fingerprint, plan_fingerprint
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import (
    AUDIT_EPOCH_SEAL_ACTION,
    AUDIT_EPOCH_SEAL_RESOURCE,
    AuditMetadata,
)
from mediguard_api.retention.recovery_record import RecoveryBlocked
from mediguard_api.tenancy.repository import TenantScope

MISSING = "missing_audit_epoch_seal"
MISMATCH = "audit_epoch_seal_mismatch"
LEGACY = "legacy_audit_epoch_seal_unsupported"


def typed_events(tenant: UUID) -> Select[AuditEvent]:
    return select(AuditEvent).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == AUDIT_EPOCH_SEAL_ACTION,
            AuditEvent.resource_type == AUDIT_EPOCH_SEAL_RESOURCE,
        ),
    )


def require_unsealed(session: Session, tenant: UUID) -> None:
    seals = select(AuditEpochSeal.id).where(AuditEpochSeal.tenant_id == tenant)
    if session.scalar(select(or_(seals.exists(), typed_events(tenant).exists()))):
        raise RecoveryBlocked(LEGACY)


def receipt_view(row: AuditEpochSeal) -> AuditEpochSealReceipt:
    return AuditEpochSealReceipt.model_validate(
        {
            "format_version": row.format_version,
            "id": row.id,
            "tenant_id": row.tenant_id,
            "actor_id": row.actor_id,
            "audit_id": row.audit_id,
            "retention_days": row.retention_days,
            "max_entries": row.max_entries,
            "checked_at": row.checked_at.astimezone(UTC),
            "cutoff": row.cutoff.astimezone(UTC),
            "latest_occurred_at": row.latest_occurred_at.astimezone(UTC),
            "through_sequence": str(row.through_sequence),
            "through_hash": row.through_hash,
            "head_sequence": str(row.head_sequence),
            "head_hash": row.head_hash,
            "dependency_sha256": row.dependency_sha256,
            "plan_sha256": row.plan_sha256,
        }
    )


def receipt_digest(receipt: AuditEpochSealReceipt) -> str:
    return fingerprint("audit-epoch-receipt-v1", receipt.model_dump(mode="json"))


def audit_metadata(receipt: AuditEpochSealReceipt) -> AuditMetadata:
    return AuditMetadata(
        outcome="success",
        reason_code="retention_approved",
        audit_epoch_seal_sha256=receipt_digest(receipt),
    )


def verified_seal(
    session: Session, tenant: UUID, verified_head: AuditHead
) -> AuditEpochSealReceipt | None:
    row = session.scalar(select(AuditEpochSeal).where(AuditEpochSeal.tenant_id == tenant))
    events = session.scalars(typed_events(tenant).limit(2)).all()
    if row is None and not events:
        return None
    if row is None or not events:
        raise RecoveryBlocked(MISSING)
    event = events[0]
    if (
        len(events) != 1
        or verified_head.tenant_id != tenant
        or event.id != row.audit_id
        or event.actor_type != "user"
        or event.user_actor_id != row.actor_id
        or event.action != AUDIT_EPOCH_SEAL_ACTION
        or event.resource_type != AUDIT_EPOCH_SEAL_RESOURCE
        or event.resource_id != row.id
        or event.sequence != row.head_sequence + 1
        or event.sequence > verified_head.last_sequence
        or event.previous_hash != row.head_hash
        or not 1 <= row.through_sequence <= row.head_sequence <= row.max_entries <= 10_000
        or row.head_sequence >= 10_000
    ):
        raise RecoveryBlocked(MISMATCH)
    try:
        receipt = receipt_view(row)
        expected_cutoff = receipt.checked_at - timedelta(days=receipt.retention_days)
        if receipt.cutoff != expected_cutoff:
            raise RecoveryBlocked(MISMATCH)
        prefix, _ = age_prefix(session, TenantScope(tenant), row.head_sequence, receipt.cutoff)
        if (
            prefix is None
            or prefix.through_sequence != receipt.through_sequence
            or prefix.through_hash != receipt.through_hash
            or prefix.latest_occurred_at != receipt.latest_occurred_at
            or prefix.dependency_sha256 != receipt.dependency_sha256
            or plan_fingerprint(
                tenant,
                row.retention_days,
                row.max_entries,
                row.head_sequence,
                row.head_hash,
                prefix,
            )
            != receipt.plan_sha256
            or event.details != audit_metadata(receipt).model_dump(mode="json", exclude_none=True)
        ):
            raise RecoveryBlocked(MISMATCH)
    except (ValueError, OverflowError):
        raise RecoveryBlocked(MISMATCH) from None
    return receipt


def seal_evidence(session: Session, tenant: UUID, verified_head: AuditHead) -> dict[UUID, str]:
    receipt = verified_seal(session, tenant, verified_head)
    return {receipt.id: receipt_digest(receipt)} if receipt is not None else {}
