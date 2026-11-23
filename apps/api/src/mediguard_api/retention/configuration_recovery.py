"""Verify each retained configuration approval against the restore snapshot."""

from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    CONFIGURATION_APPROVAL_ACTION,
    CONFIGURATION_APPROVAL_RESOURCE,
    CONFIGURATION_ERASURE_ACTION,
    CONFIGURATION_ERASURE_RESOURCE,
)
from mediguard_api.baselines.models import Baseline, BaselineRevision
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import DeviceMapping, MappingRevision
from mediguard_api.retention.configuration import configuration_fingerprint, read_publication
from mediguard_api.retention.configuration_approval import (
    ConfigurationApprovalReceipt,
    verified_receipt,
)
from mediguard_api.retention.models import (
    ConfigurationErasure,
    ConfigurationRetentionApproval,
    RetentionPolicyRevision,
)
from mediguard_api.retention.recovery_record import AUDIT_ENTRY_LIMIT, RecoveryBlocked
from mediguard_api.tenancy.repository import TenantScope

LEGACY = "configuration_approval_record_required"
MISSING = "missing_configuration_approval"
MISMATCH = "configuration_approval_mismatch"


def _audit_rows(tenant: UUID) -> Select[AuditEvent]:
    return select(AuditEvent).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == CONFIGURATION_APPROVAL_ACTION,
            AuditEvent.resource_type == CONFIGURATION_APPROVAL_RESOURCE,
        ),
    )


def _require_retained_revisions(session: Session, tenant: UUID) -> None:
    erased = select(ConfigurationErasure.id).where(ConfigurationErasure.tenant_id == tenant)
    audit = select(AuditEvent.id).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == CONFIGURATION_ERASURE_ACTION,
            AuditEvent.resource_type == CONFIGURATION_ERASURE_RESOURCE,
        ),
    )
    if session.scalar(select(or_(erased.exists(), audit.exists()))):
        raise RecoveryBlocked("configuration_erasure_record_required")


def require_covered(session: Session, tenant: UUID) -> None:
    _require_retained_revisions(session, tenant)
    approvals = select(ConfigurationRetentionApproval.id).where(
        ConfigurationRetentionApproval.tenant_id == tenant
    )
    if session.scalar(select(or_(approvals.exists(), _audit_rows(tenant).exists()))):
        raise RecoveryBlocked(LEGACY)


def _retained_fingerprint(session: Session, result: ConfigurationApprovalReceipt) -> str:
    tenant = result.tenant_id
    publication = read_publication(
        session, TenantScope(tenant), result.kind, result.parent_id, result.revision_id
    )
    parent: type[Baseline] | type[DeviceMapping]
    revision: type[BaselineRevision] | type[MappingRevision]
    if result.kind == "baseline":
        parent, revision, parent_binding = Baseline, BaselineRevision, BaselineRevision.baseline_id
    else:
        parent, revision, parent_binding = (
            DeviceMapping,
            MappingRevision,
            MappingRevision.mapping_id,
        )

    scope = session.execute(
        select(parent.device_id, parent.capture_segment_id).where(
            parent.tenant_id == tenant,
            parent.id == result.parent_id,
            parent.version >= result.published_version,
        )
    ).one_or_none()
    if scope is None:
        raise RecoveryBlocked(MISMATCH)
    history = (
        revision.tenant_id == tenant,
        parent_binding == result.parent_id,
        revision.version <= result.published_version,
    )
    count, last_publication = session.execute(
        select(func.count(revision.id), func.max(revision.recorded_at)).where(*history)
    ).one()
    if count != result.published_version or last_publication > result.approved_at:
        raise RecoveryBlocked(MISMATCH)
    successor = session.execute(
        select(revision.id, revision.version, revision.effective_from, revision.recorded_at)
        .where(*history, revision.version > publication.version)
        .order_by(revision.effective_from, revision.recorded_at.desc(), revision.version.desc())
        .limit(1)
    ).one_or_none()
    policy = session.get(RetentionPolicyRevision, (tenant, result.policy_version))
    if (
        successor is None
        or max(publication.recorded_at, successor.effective_from, successor.recorded_at)
        != result.age_basis_at
        or policy is None
        or policy.configuration_revision_days != result.retention_days
        or policy.approved_at > result.approved_at
    ):
        raise RecoveryBlocked(MISMATCH)
    return configuration_fingerprint(
        {
            "encoding": "configuration-retention-recovery-v1",
            "scope": tuple(scope),
            "receipt": result.model_dump(mode="python"),
            "publication": publication.model_dump(mode="python"),
            "successor": tuple(successor),
            "policy": (policy.version, policy.approved_at, policy.approved_by, policy.rationale),
        }
    )


def approval_evidence(session: Session, tenant: UUID) -> dict[UUID, tuple[object, ...]]:
    """Read only one tenant's bounded, mutually complete receipt and audit set."""
    _require_retained_revisions(session, tenant)
    audits: dict[UUID, AuditEvent] = {}
    for event in session.scalars(_audit_rows(tenant).limit(AUDIT_ENTRY_LIMIT + 1)):
        if event.resource_id in audits or len(audits) >= AUDIT_ENTRY_LIMIT:
            raise RecoveryBlocked(MISMATCH)
        audits[event.resource_id] = event
    rows = session.scalars(
        select(ConfigurationRetentionApproval)
        .where(ConfigurationRetentionApproval.tenant_id == tenant)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    if len(rows) > AUDIT_ENTRY_LIMIT:
        raise RecoveryBlocked(MISMATCH)
    present = {receipt.id for receipt in rows}
    if audits.keys() - present:
        raise RecoveryBlocked(MISSING)
    if present - audits.keys():
        raise RecoveryBlocked(MISMATCH)

    evidence: dict[UUID, tuple[object, ...]] = {}
    for receipt in rows:
        audit = audits[receipt.id]
        try:
            verified = verified_receipt(receipt, audit)
            retained = _retained_fingerprint(session, verified)
        except (ApiError, ValidationError):
            raise RecoveryBlocked(MISMATCH) from None
        evidence[receipt.id] = (tenant, receipt.id, audit.id, audit.entry_hash, retained)
    return evidence
