"""Expired source identities never regain access through retries or clock changes."""

from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import InstrumentedAttribute, Session
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api.errors import ApiError
from mediguard_api.retention.models import PositiveEvidenceExpirySource, RetentionRun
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
