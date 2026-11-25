"""Plan an age-qualified audit epoch against a verified local head."""

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from mediguard_api.audit import reads
from mediguard_api.audit.epoch_dependencies import DependencyLimitExceeded, dependency_proof
from mediguard_api.audit.epoch_models import AuditEpochSeal
from mediguard_api.audit.epoch_schemas import (
    AuditEpochDependencies,
    AuditEpochPrefix,
    AuditEpochPreview,
    AuditEpochQuery,
)
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import AUDIT_EPOCH_SEAL_ACTION, AUDIT_EPOCH_SEAL_RESOURCE
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.errors import ApiError
from mediguard_api.tenancy.repository import TenantScope


def typed_events(tenant: UUID) -> Select[AuditEvent]:
    return select(AuditEvent).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == AUDIT_EPOCH_SEAL_ACTION,
            AuditEvent.resource_type == AUDIT_EPOCH_SEAL_RESOURCE,
        ),
    )


def seal_evidence_present(session: Session, tenant: UUID) -> bool:
    seals = select(AuditEpochSeal.id).where(AuditEpochSeal.tenant_id == tenant)
    return session.scalar(select(seals.exists() | typed_events(tenant).exists())) is True


def fingerprint(domain: str, facts: object) -> str:
    encoded = json.dumps([domain, facts], ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return sha256(encoded.encode("ascii")).hexdigest()


def plan_fingerprint(
    tenant: UUID,
    retention_days: int,
    max_entries: int,
    head_sequence: int,
    head_hash: str,
    prefix: AuditEpochPrefix,
) -> str:
    return fingerprint(
        "audit-epoch-plan-v1",
        [
            str(tenant),
            retention_days,
            max_entries,
            str(head_sequence),
            head_hash,
            prefix.through_sequence,
            prefix.through_hash,
            prefix.latest_occurred_at.astimezone(UTC).isoformat(timespec="microseconds"),
            prefix.dependency_sha256,
        ],
    )


def age_prefix(
    session: Session, scope: TenantScope, head: int, cutoff: datetime
) -> tuple[AuditEpochPrefix | None, int | None]:
    if not 0 <= head <= 10_000:
        raise ValueError("Audit epoch head exceeds verification bounds")
    if not head:
        return None, None
    owned = AuditEvent.tenant_id == scope.tenant_id
    # Stop by sequence, even if later clocks move backwards.
    first_ineligible = session.scalar(
        select(AuditEvent.sequence)
        .where(owned, AuditEvent.sequence <= head, AuditEvent.occurred_at > cutoff)
        .order_by(AuditEvent.sequence)
        .limit(1)
    )
    through = head if first_ineligible is None else first_ineligible - 1
    if not through:
        return None, first_ineligible
    through_hash = session.scalar(
        select(AuditEvent.entry_hash).where(owned, AuditEvent.sequence == through)
    )
    latest_occurred_at = session.scalar(
        select(func.max(AuditEvent.occurred_at)).where(owned, AuditEvent.sequence <= through)
    )
    if through_hash is None or latest_occurred_at is None:
        raise ValueError("Verified audit prefix is unavailable")
    counts, digest = dependency_proof(session, scope, through_sequence=through)
    return AuditEpochPrefix(
        through_sequence=str(through),
        through_hash=through_hash,
        latest_occurred_at=latest_occurred_at,
        dependency_sha256=digest,
        dependencies=AuditEpochDependencies.model_validate(counts),
    ), first_ineligible


def preview(context: AuthContext, query: AuditEpochQuery) -> AuditEpochPreview:
    verification = reads.verification(context, query)
    scope = context.identity.scope
    try:
        cutoff = verification.checked_at.astimezone(UTC) - timedelta(days=query.retention_days)
    except (ValueError, OverflowError):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready") from None
    head = int(verification.head_sequence)
    prefix = None
    first_ineligible = None
    digest = None
    if verification.status == "verified":
        # The shared head lock remains held for candidate and dependency reads.
        try:
            prefix, first_ineligible = age_prefix(context.session, scope, head, cutoff)
        except DependencyLimitExceeded:
            raise ApiError(
                503, "audit_dependency_limit", "Audit dependency limit reached"
            ) from None
        except ValueError:
            raise ApiError(503, "audit_unavailable", "Audit preview is unavailable") from None
        if prefix is not None and head < 10_000:
            digest = plan_fingerprint(
                scope.tenant_id,
                query.retention_days,
                query.max_entries,
                head,
                verification.head_hash,
                prefix,
            )
    return AuditEpochPreview(
        retention_days=query.retention_days,
        cutoff=cutoff,
        verification=verification,
        prefix=prefix,
        first_ineligible_sequence=str(first_ineligible) if first_ineligible is not None else None,
        seal_plan_sha256=digest,
        seal_execution_available=(
            digest is not None
            and context.runtime.settings.app_env == "test"
            and not seal_evidence_present(context.session, scope.tenant_id)
        ),
    )
