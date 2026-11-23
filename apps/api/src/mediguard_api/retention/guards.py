"""Source lifecycle and historical configuration guards shared by admission paths."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api.baselines.models import Baseline, BaselineRevision
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import DeviceMapping, MappingRevision
from mediguard_api.retention.models import (
    ConfigurationErasure,
    PositiveEvidenceExpirySource,
    RetentionRun,
)
from mediguard_api.tenancy.repository import TenantScope


def source_is_active(
    tenant: UUID | InstrumentedAttribute[UUID],
    source_id: UUID | InstrumentedAttribute[UUID],
    *,
    retained_positive_expiry: UUID | None = None,
) -> ColumnElement[bool]:
    positive = PositiveEvidenceExpirySource
    approved = select(positive.source_session_id).where(
        positive.tenant_id == tenant, positive.source_session_id == source_id
    )
    # Recovery may inspect retained evidence only for its exact approved group.
    if retained_positive_expiry is not None:
        approved = approved.where(positive.expiry_id != retained_positive_expiry)
    ordinary = select(RetentionRun.id).where(
        RetentionRun.tenant_id == tenant, RetentionRun.source_session_id == source_id
    )
    return and_(
        ~ordinary.correlate_except(RetentionRun).exists(),
        ~approved.correlate_except(positive).exists(),
    )


def require_active_source(session: Session, scope: TenantScope, source_id: UUID) -> None:
    """Enforce lifecycle after the caller has established sensor ownership."""
    if not session.scalar(select(source_is_active(scope.tenant_id, source_id))):
        raise ApiError(410, "source_expired", "Source metadata has expired")


def require_retained_configuration(erasure_id: UUID | None) -> None:
    if erasure_id is not None:
        raise ApiError(
            410, "configuration_revision_erased", "Configuration revision content has expired"
        )


def require_configuration_window(
    session: Session, scope: TenantScope, segment_id: UUID, start: datetime, end: datetime
) -> None:
    erasure = ConfigurationErasure
    tenant = scope.tenant_id
    baseline = (
        select(BaselineRevision.id)
        .join(
            Baseline,
            (Baseline.tenant_id == tenant) & (Baseline.id == BaselineRevision.baseline_id),
        )
        .where(
            BaselineRevision.tenant_id == tenant,
            BaselineRevision.id == erasure.baseline_revision_id,
            Baseline.capture_segment_id == segment_id,
        )
    )
    mapping = (
        select(MappingRevision.id)
        .join(
            DeviceMapping,
            (DeviceMapping.tenant_id == tenant) & (DeviceMapping.id == MappingRevision.mapping_id),
        )
        .where(
            MappingRevision.tenant_id == tenant,
            MappingRevision.id == erasure.mapping_revision_id,
            DeviceMapping.capture_segment_id == segment_id,
        )
    )
    # Reviewed fixture end is inclusive. The erased selection interval is half-open.
    overlap = select(erasure.id).where(
        erasure.tenant_id == tenant,
        erasure.selection_start.is_not(None),
        erasure.selection_start <= end,
        erasure.selection_until > start,
        or_(baseline.exists(), mapping.exists()),
    )
    if session.scalar(select(overlap.exists())):
        raise ApiError(
            410, "source_configuration_erased", "Reviewed source configuration has expired"
        )
