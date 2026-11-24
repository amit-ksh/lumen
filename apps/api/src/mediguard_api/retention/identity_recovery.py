"""Verify exact retained identity approval evidence in a read-only restore snapshot."""

from datetime import datetime
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Select, or_, select, text
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    DEVICE_ERASURE_ACTION,
    DEVICE_ERASURE_RESOURCE,
    IDENTITY_APPROVAL_ACTION,
    IDENTITY_APPROVAL_RESOURCE,
)
from mediguard_api.detection.temporal_models import SourceWindowClock
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import Device
from mediguard_api.retention import identity_binding
from mediguard_api.retention.configuration import configuration_fingerprint
from mediguard_api.retention.guards import source_is_active
from mediguard_api.retention.identity_approval import IdentityApprovalReceipt, verified_receipt
from mediguard_api.retention.models import (
    DeviceErasure,
    IdentityRetentionApproval,
    RetentionPolicyRevision,
)
from mediguard_api.retention.recovery_record import AUDIT_ENTRY_LIMIT, RecoveryBlocked
from mediguard_api.sources.models import SourceCompletion, SourceSession

LEGACY = "identity_approval_record_required"
MISSING = "missing_identity_approval"
MISMATCH = "identity_approval_mismatch"


def _audit_rows(tenant: UUID) -> Select[AuditEvent]:
    return select(AuditEvent).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == IDENTITY_APPROVAL_ACTION,
            AuditEvent.resource_type == IDENTITY_APPROVAL_RESOURCE,
        ),
    )


def _approval_rows(tenant: UUID) -> Select[IdentityRetentionApproval]:
    return select(IdentityRetentionApproval).where(IdentityRetentionApproval.tenant_id == tenant)


def _require_intact_device_history(session: Session, tenant: UUID) -> None:
    marker = select(Device.id).where(Device.tenant_id == tenant, Device.erasure_id.is_not(None))
    receipt = select(DeviceErasure.id).where(DeviceErasure.tenant_id == tenant)
    audit = select(AuditEvent.id).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == DEVICE_ERASURE_ACTION,
            AuditEvent.resource_type == DEVICE_ERASURE_RESOURCE,
        ),
    )
    if session.scalar(select(or_(marker.exists(), receipt.exists(), audit.exists()))):
        raise RecoveryBlocked("device_erasure_record_required")


def require_covered(session: Session, tenant: UUID) -> None:
    _require_intact_device_history(session, tenant)
    if session.scalar(select(or_(_approval_rows(tenant).exists(), _audit_rows(tenant).exists()))):
        raise RecoveryBlocked(LEGACY)


def _source_age(session: Session, tenant: UUID, source: UUID) -> datetime | None:
    return session.scalar(
        select(SourceWindowClock.finalized_at)
        .select_from(SourceSession)
        .join(
            SourceCompletion,
            (SourceCompletion.tenant_id == tenant)
            & (SourceCompletion.source_session_id == SourceSession.id),
        )
        .join(
            SourceWindowClock,
            (SourceWindowClock.tenant_id == tenant)
            & (SourceWindowClock.source_session_id == SourceSession.id)
            & (SourceWindowClock.completion_id == SourceCompletion.id),
        )
        .where(
            SourceSession.tenant_id == tenant,
            SourceSession.id == source,
            SourceSession.created_at <= SourceCompletion.completed_at,
            SourceCompletion.completed_at <= SourceWindowClock.finalized_at,
            ~source_is_active(tenant, source),
        )
    )


def _retained_scope(
    session: Session, tenant: UUID, kind: identity_binding.IdentityKind, root: UUID
) -> tuple[datetime, str]:
    if kind == "device":
        age = session.scalar(
            select(Device.archived_at).where(
                Device.tenant_id == tenant,
                Device.id == root,
                Device.created_at <= Device.archived_at,
            )
        )
        rows = identity_binding.device_rows(tenant, root)
    else:
        age = _source_age(session, tenant, root)
        rows = identity_binding.source_rows(tenant, root)
    if age is None:
        raise RecoveryBlocked(MISMATCH)
    scope = session.execute(select(rows)).scalar_one()
    count = scope["rows"]
    if not isinstance(count, int) or count > identity_binding.MAX_IDENTITY_REVIEW_ROWS:
        raise RecoveryBlocked(MISMATCH)
    return age, configuration_fingerprint(scope)


def _original_policy(session: Session, receipt: IdentityApprovalReceipt) -> str:
    table = RetentionPolicyRevision.__table__
    row = (
        session.execute(
            select(table).where(
                table.c.tenant_id == receipt.tenant_id, table.c.version == receipt.policy_version
            )
        )
        .mappings()
        .one_or_none()
    )
    period = (
        "archived_device_days" if receipt.kind == "device" else "completed_source_identity_days"
    )
    if (
        row is None
        or row[period] != receipt.retention_days
        or row["approved_at"] > receipt.approved_at
    ):
        raise RecoveryBlocked(MISMATCH)
    return configuration_fingerprint(dict(row))


def evidence(session: Session, tenant: UUID) -> dict[UUID, tuple[object, ...]]:
    """Verify the receipt, audit, authoritative clock and exact retained graph."""
    _require_intact_device_history(session, tenant)
    audits: dict[UUID, AuditEvent] = {}
    for event in session.scalars(_audit_rows(tenant).limit(AUDIT_ENTRY_LIMIT + 1)):
        if event.resource_id in audits or len(audits) >= AUDIT_ENTRY_LIMIT:
            raise RecoveryBlocked(MISMATCH)
        audits[event.resource_id] = event
    rows = session.scalars(_approval_rows(tenant).limit(AUDIT_ENTRY_LIMIT + 1)).all()
    if len(rows) > AUDIT_ENTRY_LIMIT:
        raise RecoveryBlocked(MISMATCH)
    present = {row.id for row in rows}
    if audits.keys() - present:
        raise RecoveryBlocked(MISSING)
    if present - audits.keys():
        raise RecoveryBlocked(MISMATCH)
    if not rows:
        return {}

    # PostgreSQL renders timestamptz in to_jsonb using the session timezone.
    session.execute(text("SET LOCAL TIME ZONE 'UTC'"))
    scopes: dict[tuple[identity_binding.IdentityKind, UUID], tuple[datetime, str]] = {}
    approvals: dict[UUID, tuple[object, ...]] = {}
    for row in rows:
        audit = audits[row.id]
        try:
            receipt = verified_receipt(row, audit)
        except (ApiError, ValidationError):
            raise RecoveryBlocked(MISMATCH) from None
        key = (receipt.kind, receipt.identity_id)
        retained = scopes.get(key)
        if retained is None:
            retained = _retained_scope(session, tenant, *key)
            scopes[key] = retained
        age, digest = retained
        if age != receipt.age_basis_at:
            raise RecoveryBlocked(MISMATCH)
        policy = _original_policy(session, receipt)
        approvals[row.id] = (tenant, row.id, audit.id, audit.entry_hash, digest, policy)
    return approvals
