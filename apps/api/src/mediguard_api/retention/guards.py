"""Expired source identities never regain access through retries or clock changes."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import InstrumentedAttribute, Session
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api.errors import ApiError
from mediguard_api.retention.models import RetentionRun
from mediguard_api.tenancy.repository import TenantScope


def source_is_active(
    tenant: InstrumentedAttribute[UUID], source_id: InstrumentedAttribute[UUID]
) -> ColumnElement[bool]:
    return ~(
        select(RetentionRun.id)
        .where(RetentionRun.tenant_id == tenant, RetentionRun.source_session_id == source_id)
        .correlate_except(RetentionRun)
        .exists()
    )


def require_active_source(session: Session, scope: TenantScope, source_id: UUID) -> None:
    """Enforce lifecycle after the caller has established sensor ownership."""
    expired = session.scalar(
        select(RetentionRun.id).where(
            RetentionRun.tenant_id == scope.tenant_id,
            RetentionRun.source_session_id == source_id,
        )
    )
    if expired is not None:
        raise ApiError(410, "source_expired", "Source metadata has expired")
