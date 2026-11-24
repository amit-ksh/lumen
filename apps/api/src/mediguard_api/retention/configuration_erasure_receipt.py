"""Verify an erased revision's retained header and its original and removal audits."""

from uuid import UUID

from pydantic import AwareDatetime, Field, ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    CONFIGURATION_ERASURE_ACTION,
    CONFIGURATION_ERASURE_RESOURCE,
    AuditMetadata,
    hash_entry,
)
from mediguard_api.baselines.models import (
    Baseline,
    BaselineDomain,
    BaselinePeer,
    BaselineRevision,
    BaselineService,
)
from mediguard_api.baselines.schemas import RevisionView as BaselineRevisionView
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import DeviceMapping, MappingRevision
from mediguard_api.inventory.schemas import RevisionView as MappingRevisionView
from mediguard_api.retention.configuration import (
    ConfigurationKind,
    SelectionWindow,
    configuration_fingerprint,
)
from mediguard_api.retention.configuration_approval import (
    ConfigurationApprovalReceipt,
    Hash,
)
from mediguard_api.retention.configuration_approval import verified_receipt as verified_approval
from mediguard_api.retention.models import ConfigurationErasure, ConfigurationRetentionApproval
from mediguard_api.retention.schemas import RetentionView

type Publication = BaselineRevisionView | MappingRevisionView


class ConfigurationErasureReceipt(RetentionView):
    id: UUID
    tenant_id: UUID
    approval_id: UUID
    kind: ConfigurationKind
    parent_id: UUID
    revision_id: UUID
    revision_version: int = Field(ge=1, le=2**31 - 1)
    actor_id: UUID
    erased_at: AwareDatetime
    selection_window: SelectionWindow | None
    plan_sha256: Hash
    removed_peer_rows: int = Field(ge=0, le=100)
    removed_service_rows: int = Field(ge=0, le=100)


def unavailable() -> ApiError:
    return ApiError(
        503, "configuration_erasure_unavailable", "Configuration erasure is unavailable"
    )


def header_facts(
    publication: Publication | BaselineRevision | MappingRevision,
    device_id: UUID,
    segment_id: UUID,
) -> tuple[object, ...]:
    binding: tuple[UUID, ...]
    if isinstance(publication, (BaselineRevision, BaselineRevisionView)):
        binding = (
            publication.baseline_id,
            publication.owner_user_id,
            publication.approved_by_user_id,
        )
    else:
        binding = (publication.mapping_id, publication.actor_user_id)
    return (
        publication.id,
        publication.tenant_id,
        *binding,
        device_id,
        segment_id,
        publication.version,
        publication.state,
        publication.recorded_at,
        publication.effective_from,
        publication.effective_until,
    )


def audit_metadata(
    receipt: ConfigurationErasureReceipt,
    approval: ConfigurationApprovalReceipt,
    publication_sha256: str,
    header: tuple[object, ...],
) -> AuditMetadata:
    return AuditMetadata(
        reason_code="retention_approved",
        configuration_erasure_sha256=configuration_fingerprint(
            (
                "configuration-retention-erasure-v1",
                receipt.model_dump(mode="python"),
                approval.model_dump(mode="python"),
                publication_sha256,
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
                AuditEvent.action == CONFIGURATION_ERASURE_ACTION,
                AuditEvent.resource_type == CONFIGURATION_ERASURE_RESOURCE,
            ),
        )
        .limit(2)
    ).all()
    if len(rows) > 1:
        raise unavailable()
    return rows[0] if rows else None


def _retained_header(
    session: Session, row: ConfigurationErasure, original: ConfigurationApprovalReceipt
) -> tuple[BaselineRevision | MappingRevision, UUID, UUID]:
    tenant, revision_id, parent_id = row.tenant_id, original.revision_id, original.parent_id
    if original.kind == "baseline":
        baseline = session.execute(
            select(BaselineRevision, Baseline.device_id, Baseline.capture_segment_id)
            .join(Baseline, (Baseline.tenant_id == tenant) & (Baseline.id == parent_id))
            .where(
                BaselineRevision.tenant_id == tenant,
                BaselineRevision.id == revision_id,
                BaselineRevision.baseline_id == parent_id,
                BaselineRevision.erasure_id == row.id,
                BaselineRevision.rationale.is_(None),
                BaselineRevision.connection_byte_limit.is_(None),
                BaselineRevision.peer_count == 0,
                BaselineRevision.service_count == 0,
                BaselineRevision.domain_count == 0,
                ~select(BaselinePeer.id)
                .where(BaselinePeer.tenant_id == tenant, BaselinePeer.revision_id == revision_id)
                .exists(),
                ~select(BaselineService.id)
                .where(
                    BaselineService.tenant_id == tenant, BaselineService.revision_id == revision_id
                )
                .exists(),
                ~select(BaselineDomain.id)
                .where(
                    BaselineDomain.tenant_id == tenant, BaselineDomain.revision_id == revision_id
                )
                .exists(),
            )
            .execution_options(populate_existing=True)
        ).one_or_none()
        if baseline is not None:
            header, device, segment = baseline
            return header, device, segment
    else:
        mapping = session.execute(
            select(MappingRevision, DeviceMapping.device_id, DeviceMapping.capture_segment_id)
            .join(
                DeviceMapping, (DeviceMapping.tenant_id == tenant) & (DeviceMapping.id == parent_id)
            )
            .where(
                MappingRevision.tenant_id == tenant,
                MappingRevision.id == revision_id,
                MappingRevision.mapping_id == parent_id,
                MappingRevision.erasure_id == row.id,
                MappingRevision.rationale.is_(None),
                MappingRevision.address.is_(None),
                MappingRevision.identity_confidence.is_(None),
            )
            .execution_options(populate_existing=True)
        ).one_or_none()
        if mapping is not None:
            mapping_header, device, segment = mapping
            return mapping_header, device, segment
    raise unavailable()


def verified_erasure(
    session: Session, row: ConfigurationErasure, audit: AuditEvent | None
) -> ConfigurationErasureReceipt:
    tenant = row.tenant_id
    original = session.execute(
        select(ConfigurationRetentionApproval, AuditEvent)
        .join(
            AuditEvent,
            (AuditEvent.tenant_id == tenant)
            & (AuditEvent.id == ConfigurationRetentionApproval.audit_id),
        )
        .where(
            ConfigurationRetentionApproval.tenant_id == tenant,
            ConfigurationRetentionApproval.id == row.approval_id,
        )
    ).one_or_none()
    if original is None:
        raise unavailable()
    try:
        approved_row, approved_audit = original
        approved = verified_approval(approved_row, approved_audit)
        if (
            audit is None
            or audit.id != row.audit_id
            or audit.tenant_id != tenant
            or audit.resource_id != row.id
            or audit.action != CONFIGURATION_ERASURE_ACTION
            or audit.resource_type != CONFIGURATION_ERASURE_RESOURCE
            or audit.actor_type != "user"
            or audit.user_actor_id != row.actor_id
            or audit.sequence <= approved_audit.sequence
            or audit.entry_hash != hash_entry(audit)
            or row.erased_at < approved.approved_at
            or row.baseline_revision_id
            != (approved.revision_id if approved.kind == "baseline" else None)
            or row.mapping_revision_id
            != (approved.revision_id if approved.kind == "mapping" else None)
        ):
            raise unavailable()
        header, device, segment = _retained_header(session, row, approved)
        if (
            header.version >= approved.published_version
            or (row.selection_start is None) != (row.selection_until is None)
            or (row.selection_start is not None and row.selection_start != header.effective_from)
            or (
                row.selection_until is not None
                and not header.effective_from < row.selection_until <= approved.age_basis_at
            )
        ):
            raise unavailable()
        window = (
            SelectionWindow(start=row.selection_start, until=row.selection_until)
            if row.selection_start is not None
            else None
        )
        result = ConfigurationErasureReceipt(
            id=row.id,
            tenant_id=tenant,
            approval_id=approved.id,
            kind=approved.kind,
            parent_id=approved.parent_id,
            revision_id=approved.revision_id,
            revision_version=header.version,
            actor_id=row.actor_id,
            erased_at=row.erased_at,
            selection_window=window,
            plan_sha256=row.plan_sha256,
            removed_peer_rows=row.removed_peer_rows,
            removed_service_rows=row.removed_service_rows,
        )
        metadata = audit_metadata(
            result, approved, row.publication_sha256, header_facts(header, device, segment)
        )
    except (ApiError, ValidationError):
        raise unavailable() from None
    if audit.details != metadata.model_dump(mode="json", exclude_none=True):
        raise unavailable()
    return result
