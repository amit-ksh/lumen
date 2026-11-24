"""Verify exact retained identity approval evidence in a read-only restore snapshot."""

from dataclasses import dataclass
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
from mediguard_api.retention.device_erasure_receipt import verified_erasure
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
ERASURE_LEGACY = "device_erasure_record_required"
ERASURE_MISSING = "missing_device_erasure"
ERASURE_MISMATCH = "device_erasure_mismatch"


@dataclass(frozen=True)
class IdentityEvidence:
    approvals: dict[UUID, tuple[object, ...]]
    device_erasures: dict[UUID, tuple[object, ...]]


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


def _erasure_audits(tenant: UUID) -> Select[AuditEvent]:
    return select(AuditEvent).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == DEVICE_ERASURE_ACTION,
            AuditEvent.resource_type == DEVICE_ERASURE_RESOURCE,
        ),
    )


def _erasure_rows(tenant: UUID) -> Select[DeviceErasure]:
    return select(DeviceErasure).where(DeviceErasure.tenant_id == tenant)


def _erasure_markers(tenant: UUID) -> Select[UUID, UUID | None]:
    return select(Device.id, Device.erasure_id).where(
        Device.tenant_id == tenant, Device.erasure_id.is_not(None)
    )


def _require_intact_device_history(session: Session, tenant: UUID) -> None:
    if session.scalar(
        select(
            or_(
                _erasure_markers(tenant).exists(),
                _erasure_rows(tenant).exists(),
                _erasure_audits(tenant).exists(),
            )
        )
    ):
        raise RecoveryBlocked(ERASURE_LEGACY)


def _device_erasures(
    session: Session,
    tenant: UUID,
    scopes: dict[tuple[identity_binding.IdentityKind, UUID], tuple[datetime, str]],
) -> dict[UUID, tuple[object, ...]]:
    audits: dict[UUID, AuditEvent] = {}
    for event in session.scalars(_erasure_audits(tenant).limit(AUDIT_ENTRY_LIMIT + 1)):
        if event.resource_id in audits or len(audits) >= AUDIT_ENTRY_LIMIT:
            raise RecoveryBlocked(ERASURE_MISMATCH)
        audits[event.resource_id] = event
    rows = session.scalars(_erasure_rows(tenant).limit(AUDIT_ENTRY_LIMIT + 1)).all()
    if len(rows) > AUDIT_ENTRY_LIMIT:
        raise RecoveryBlocked(ERASURE_MISMATCH)

    expected = {(row.device_id, row.id) for row in rows}
    markers = session.execute(_erasure_markers(tenant).limit(AUDIT_ENTRY_LIMIT + 1)).all()
    if (
        len(markers) > AUDIT_ENTRY_LIMIT
        or {(device, operation) for device, operation in markers} != expected
    ):
        raise RecoveryBlocked(ERASURE_MISMATCH)
    ids = {row.id for row in rows}
    if audits.keys() - ids:
        raise RecoveryBlocked(ERASURE_MISSING)
    if ids - audits.keys():
        raise RecoveryBlocked(ERASURE_MISMATCH)

    evidence: dict[UUID, tuple[object, ...]] = {}
    for row in rows:
        audit = audits[row.id]
        try:
            verified_erasure(session, row, audit)
        except (ApiError, ValidationError):
            raise RecoveryBlocked(ERASURE_MISMATCH) from None
        scope = scopes.get(("device", row.device_id))
        if scope is None:
            raise RecoveryBlocked(ERASURE_MISMATCH)
        evidence[row.id] = (
            tenant,
            row.id,
            row.device_id,
            row.approval_id,
            audit.id,
            audit.entry_hash,
            row.plan_sha256,
            row.device_sha256,
            scope[1],
        )
    return evidence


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


def evidence(
    session: Session, tenant: UUID, *, cover_device_erasure: bool = True
) -> IdentityEvidence:
    """Verify approvals, device erasures and their exact retained graph."""
    if not cover_device_erasure:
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
    # PostgreSQL renders timestamptz in to_jsonb using the session timezone.
    if rows:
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
    erasures = _device_erasures(session, tenant, scopes) if cover_device_erasure else {}
    return IdentityEvidence(approvals, erasures)
