"""Read-only planning for a possible audit epoch. The local chain remains intact."""

from datetime import UTC, timedelta

from sqlalchemy import func, select

from mediguard_api.audit import reads
from mediguard_api.audit.epoch_dependencies import count_dependencies
from mediguard_api.audit.epoch_schemas import (
    AuditEpochDependencies,
    AuditEpochPrefix,
    AuditEpochPreview,
    AuditEpochQuery,
)
from mediguard_api.audit.models import AuditEvent
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.errors import ApiError


def preview(context: AuthContext, query: AuditEpochQuery) -> AuditEpochPreview:
    verification = reads.verification(context, query)
    try:
        cutoff = verification.checked_at.astimezone(UTC) - timedelta(days=query.retention_days)
    except (ValueError, OverflowError):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready") from None

    prefix = None
    first_ineligible = None
    head = int(verification.head_sequence)
    if verification.status == "verified" and head:
        scope = context.identity.scope
        owned = AuditEvent.tenant_id == scope.tenant_id
        # The shared head lock is still held. Stop by sequence, even if later clocks
        # move backwards. Only rows in the verified interval can enter the preview.
        first_ineligible = context.session.scalar(
            select(AuditEvent.sequence)
            .where(owned, AuditEvent.sequence <= head, AuditEvent.occurred_at > cutoff)
            .order_by(AuditEvent.sequence)
            .limit(1)
        )
        through = head if first_ineligible is None else first_ineligible - 1
        if through:
            through_hash = context.session.scalar(
                select(AuditEvent.entry_hash).where(owned, AuditEvent.sequence == through)
            )
            latest_occurred_at = context.session.scalar(
                select(func.max(AuditEvent.occurred_at)).where(
                    owned, AuditEvent.sequence <= through
                )
            )
            if through_hash is None or latest_occurred_at is None:
                raise ApiError(503, "audit_unavailable", "Audit preview is unavailable")
            prefix = AuditEpochPrefix(
                through_sequence=str(through),
                through_hash=through_hash,
                latest_occurred_at=latest_occurred_at,
                dependencies=AuditEpochDependencies.model_validate(
                    count_dependencies(context.session, scope, through_sequence=through)
                ),
            )
    return AuditEpochPreview(
        retention_days=query.retention_days,
        cutoff=cutoff,
        verification=verification,
        prefix=prefix,
        first_ineligible_sequence=str(first_ineligible) if first_ineligible is not None else None,
    )
