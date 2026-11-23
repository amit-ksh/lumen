"""Verify each retained configuration approval against the restore snapshot."""

from dataclasses import dataclass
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
from mediguard_api.ingestion.models import EventIdentityCandidate, NetworkEvent
from mediguard_api.inventory.models import DeviceMapping, MappingRevision
from mediguard_api.retention.configuration import (
    ConfigurationKind,
    configuration_fingerprint,
    read_publication,
)
from mediguard_api.retention.configuration_approval import (
    ConfigurationApprovalReceipt,
    verified_receipt,
)
from mediguard_api.retention.configuration_erasure_receipt import (
    ConfigurationErasureReceipt,
    verified_erasure,
)
from mediguard_api.retention.guards import source_is_active
from mediguard_api.retention.models import (
    ConfigurationErasure,
    ConfigurationRetentionApproval,
    RetentionPolicyRevision,
)
from mediguard_api.retention.recovery_record import AUDIT_ENTRY_LIMIT, RecoveryBlocked
from mediguard_api.sources.models import SourceSession
from mediguard_api.tenancy.repository import TenantScope

LEGACY = "configuration_approval_record_required"
MISSING = "missing_configuration_approval"
MISMATCH = "configuration_approval_mismatch"
ERASURE_LEGACY = "configuration_erasure_record_required"
ERASURE_MISSING = "missing_configuration_erasure"
ERASURE_MISMATCH = "configuration_erasure_mismatch"


@dataclass(frozen=True)
class ErasedPublication:
    receipt: ConfigurationErasureReceipt
    publication_sha256: str


@dataclass(frozen=True)
class ConfigurationEvidence:
    approvals: dict[UUID, tuple[object, ...]]
    erasures: dict[UUID, tuple[object, ...]]


def _erasure_audits(tenant: UUID) -> Select[AuditEvent]:
    return select(AuditEvent).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == CONFIGURATION_ERASURE_ACTION,
            AuditEvent.resource_type == CONFIGURATION_ERASURE_RESOURCE,
        ),
    )


def _erasure_rows(tenant: UUID) -> Select[ConfigurationErasure]:
    return select(ConfigurationErasure).where(ConfigurationErasure.tenant_id == tenant)


def _marks(
    tenant: UUID, model: type[BaselineRevision] | type[MappingRevision]
) -> Select[UUID, UUID | None]:
    return select(model.id, model.erasure_id).where(
        model.tenant_id == tenant, model.erasure_id.is_not(None)
    )


def _erasures(
    session: Session,
    tenant: UUID,
) -> tuple[
    dict[tuple[ConfigurationKind, UUID], ErasedPublication],
    dict[UUID, tuple[object, ...]],
]:
    hashes: dict[UUID, AuditEvent] = {}
    for event in session.scalars(_erasure_audits(tenant).limit(AUDIT_ENTRY_LIMIT + 1)):
        if event.resource_id in hashes or len(hashes) >= AUDIT_ENTRY_LIMIT:
            raise RecoveryBlocked(ERASURE_MISMATCH)
        hashes[event.resource_id] = event
    rows = session.scalars(_erasure_rows(tenant).limit(AUDIT_ENTRY_LIMIT + 1)).all()
    if len(rows) > AUDIT_ENTRY_LIMIT:
        raise RecoveryBlocked(ERASURE_MISMATCH)
    ids = {row.id for row in rows}
    if hashes.keys() - ids:
        raise RecoveryBlocked(ERASURE_MISSING)
    if ids - hashes.keys():
        raise RecoveryBlocked(ERASURE_MISMATCH)

    publications: dict[tuple[ConfigurationKind, UUID], ErasedPublication] = {}
    bindings: dict[UUID, tuple[object, ...]] = {}
    for row in rows:
        audit = hashes[row.id]
        try:
            verified = verified_erasure(session, row, audit)
        except (ApiError, ValidationError):
            raise RecoveryBlocked(ERASURE_MISMATCH) from None
        key = verified.kind, verified.revision_id
        if key in publications:
            raise RecoveryBlocked(ERASURE_MISMATCH)
        publications[key] = ErasedPublication(verified, row.publication_sha256)
        bindings[row.id] = (
            tenant,
            row.id,
            audit.id,
            audit.entry_hash,
            row.plan_sha256,
            row.publication_sha256,
        )

    expected = {
        (kind, revision, item.receipt.id) for (kind, revision), item in publications.items()
    }
    marks: set[tuple[ConfigurationKind, UUID, UUID | None]] = set()
    kinds: tuple[tuple[ConfigurationKind, type[BaselineRevision] | type[MappingRevision]], ...] = (
        ("baseline", BaselineRevision),
        ("mapping", MappingRevision),
    )
    for kind, model in kinds:
        for revision, operation in session.execute(
            _marks(tenant, model).limit(AUDIT_ENTRY_LIMIT + 1)
        ):
            if len(marks) >= AUDIT_ENTRY_LIMIT:
                raise RecoveryBlocked(ERASURE_MISMATCH)
            marks.add((kind, revision, operation))
    if marks != expected:
        raise RecoveryBlocked(ERASURE_MISMATCH)
    return publications, bindings


def _require_unreferenced(
    session: Session, receipt: ConfigurationErasureReceipt, segment_id: UUID
) -> None:
    tenant, revision = receipt.tenant_id, receipt.revision_id
    event_revision = (
        NetworkEvent.baseline_revision_id
        if receipt.kind == "baseline"
        else NetworkEvent.mapping_revision_id
    )
    events = select(NetworkEvent.id).where(
        NetworkEvent.tenant_id == tenant, event_revision == revision
    )
    candidates = select(EventIdentityCandidate.event_id).where(
        EventIdentityCandidate.tenant_id == tenant,
        EventIdentityCandidate.mapping_revision_id == revision,
    )
    pins = [events.exists()]
    if receipt.kind == "mapping":
        pins.append(candidates.exists())
    window = receipt.selection_window
    if window is not None:
        if window.until is None:
            raise RecoveryBlocked(ERASURE_MISMATCH)
        pins.append(
            select(SourceSession.id)
            .where(
                SourceSession.tenant_id == tenant,
                SourceSession.capture_segment_id == segment_id,
                source_is_active(tenant, SourceSession.id),
                SourceSession.synthetic_start_at < window.until,
                SourceSession.synthetic_end_at >= window.start,
            )
            .exists()
        )
    if session.scalar(select(or_(*pins))):
        raise RecoveryBlocked(ERASURE_MISMATCH)


def _audit_rows(tenant: UUID) -> Select[AuditEvent]:
    return select(AuditEvent).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == CONFIGURATION_APPROVAL_ACTION,
            AuditEvent.resource_type == CONFIGURATION_APPROVAL_RESOURCE,
        ),
    )


def _require_retained_revisions(session: Session, tenant: UUID) -> None:
    if session.scalar(
        select(
            or_(
                _erasure_rows(tenant).exists(),
                _erasure_audits(tenant).exists(),
                _marks(tenant, BaselineRevision).exists(),
                _marks(tenant, MappingRevision).exists(),
            )
        )
    ):
        raise RecoveryBlocked(ERASURE_LEGACY)


def require_covered(session: Session, tenant: UUID) -> None:
    _require_retained_revisions(session, tenant)
    approvals = select(ConfigurationRetentionApproval.id).where(
        ConfigurationRetentionApproval.tenant_id == tenant
    )
    if session.scalar(select(or_(approvals.exists(), _audit_rows(tenant).exists()))):
        raise RecoveryBlocked(LEGACY)


def _retained_fingerprint(
    session: Session, result: ConfigurationApprovalReceipt, erasure: ErasedPublication | None
) -> str:
    tenant = result.tenant_id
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
    device_id, segment_id = scope
    publication_facts: object
    if erasure is None:
        publication = read_publication(
            session, TenantScope(tenant), result.kind, result.parent_id, result.revision_id
        )
        version, recorded_at, effective_from = (
            publication.version,
            publication.recorded_at,
            publication.effective_from,
        )
        publication_facts = publication.model_dump(mode="python")
    else:
        header = session.execute(
            select(revision.version, revision.recorded_at, revision.effective_from).where(
                revision.tenant_id == tenant,
                parent_binding == result.parent_id,
                revision.id == result.revision_id,
                revision.erasure_id == erasure.receipt.id,
            )
        ).one_or_none()
        if header is None:
            raise RecoveryBlocked(ERASURE_MISMATCH)
        version, recorded_at, effective_from = header
        publication_facts = (erasure.receipt.id, erasure.publication_sha256)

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
        .where(*history, revision.version > version)
        .order_by(revision.effective_from, revision.recorded_at.desc(), revision.version.desc())
        .limit(1)
    ).one_or_none()
    policy = session.get(RetentionPolicyRevision, (tenant, result.policy_version))
    if (
        successor is None
        or max(recorded_at, successor.effective_from, successor.recorded_at) != result.age_basis_at
        or policy is None
        or policy.configuration_revision_days != result.retention_days
        or policy.approved_at > result.approved_at
    ):
        raise RecoveryBlocked(MISMATCH)
    if erasure is not None and erasure.receipt.approval_id == result.id:
        window = erasure.receipt.selection_window
        expected = (
            (effective_from, successor.effective_from)
            if effective_from < successor.effective_from
            else None
        )
        actual = (window.start, window.until) if window is not None else None
        if actual != expected:
            raise RecoveryBlocked(ERASURE_MISMATCH)
        _require_unreferenced(session, erasure.receipt, segment_id)
    return configuration_fingerprint(
        {
            "encoding": (
                "configuration-retention-erased-recovery-v1"
                if erasure is not None
                else "configuration-retention-recovery-v1"
            ),
            "scope": (device_id, segment_id),
            "receipt": result.model_dump(mode="python"),
            "publication": publication_facts,
            "successor": tuple(successor),
            "policy": (policy.version, policy.approved_at, policy.approved_by, policy.rationale),
        }
    )


def evidence(
    session: Session, tenant: UUID, *, cover_erasure: bool = True
) -> ConfigurationEvidence:
    """Verify one tenant's exact approval and erasure sets against retained history."""
    if cover_erasure:
        publications, erasures = _erasures(session, tenant)
    else:
        _require_retained_revisions(session, tenant)
        publications, erasures = {}, {}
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

    approvals: dict[UUID, tuple[object, ...]] = {}
    for receipt in rows:
        audit = audits[receipt.id]
        try:
            verified = verified_receipt(receipt, audit)
            retained = _retained_fingerprint(
                session, verified, publications.get((verified.kind, verified.revision_id))
            )
        except (ApiError, ValidationError):
            raise RecoveryBlocked(MISMATCH) from None
        approvals[receipt.id] = (tenant, receipt.id, audit.id, audit.entry_hash, retained)
    return ConfigurationEvidence(approvals, erasures)
