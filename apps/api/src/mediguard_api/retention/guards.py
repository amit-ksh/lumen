"""Expired source identities never regain access through retries or clock changes."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediguard_api.errors import ApiError
from mediguard_api.retention.models import RetentionRun
from mediguard_api.tenancy.repository import TenantScope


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
