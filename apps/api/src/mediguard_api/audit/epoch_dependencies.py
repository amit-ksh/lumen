"""Count retained history linked to a tenant's verified audit prefix."""

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import ColumnElement, FromClause

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    INVESTIGATION_ERASURE_ACTION,
    INVESTIGATION_ERASURE_RESOURCE,
    AuditAction,
    ResourceType,
)
from mediguard_api.investigations.models import InvestigationHistory
from mediguard_api.retention.models import (
    ConfigurationErasure,
    ConfigurationRetentionApproval,
    DeviceErasure,
    IdentityRetentionApproval,
    PositiveErasureChunk,
    PositiveEvidenceErasure,
    PositiveEvidenceExpiry,
)
from mediguard_api.tenancy.repository import TenantScope

RECEIPT_HISTORY = (
    ("identity_retention_approvals", IdentityRetentionApproval.__table__),
    ("device_erasures", DeviceErasure.__table__),
    ("configuration_retention_approvals", ConfigurationRetentionApproval.__table__),
    ("configuration_erasures", ConfigurationErasure.__table__),
    ("positive_evidence_expiries", PositiveEvidenceExpiry.__table__),
    ("positive_evidence_erasure_runs", PositiveEvidenceErasure.__table__),
)

# Recovery also locates audit evidence by action or resource without an audit ID FK.
# Count either match so an inconsistent binding is still visible in the preview.
LEGACY_HISTORY: tuple[tuple[str, AuditAction, ResourceType], ...] = (
    ("source_retention_events", "retention.started", "retention_run"),
    ("session_retention_events", "retention.sessions_removed", "session_retention_run"),
    (
        "credential_retention_events",
        "retention.credential_proofs_erased",
        "credential_retention_run",
    ),
    (
        "heartbeat_retention_events",
        "retention.heartbeat_diagnostics_erased",
        "heartbeat_retention_run",
    ),
    (
        "saved_filter_retention_events",
        "saved_filter.retention_applied",
        "saved_filter_retention_run",
    ),
    (
        "investigation_hold_events",
        "incident.retention_hold_changed",
        "investigation_retention_hold",
    ),
    (
        "investigation_retirement_events",
        INVESTIGATION_ERASURE_ACTION,
        INVESTIGATION_ERASURE_RESOURCE,
    ),
)


def count_dependencies(
    session: Session, scope: TenantScope, *, through_sequence: int
) -> dict[str, int]:
    if not 0 <= through_sequence <= 10_000:
        raise ValueError("Invalid audit prefix bound")

    prefix = (
        select(
            AuditEvent.tenant_id,
            AuditEvent.id,
            AuditEvent.action,
            AuditEvent.resource_type,
            AuditEvent.resource_id,
        )
        .where(
            AuditEvent.tenant_id == scope.tenant_id,
            AuditEvent.sequence >= 1,
            AuditEvent.sequence <= through_sequence,
        )
        .cte("audit_epoch_prefix")
    )
    # Each additional predicate follows the corresponding FK binding. These
    # also allow indexed lookups on the receipt keys or the investigation's
    # tenant, kind and incident. Chunks already index tenant and audit ID.
    history_links: list[tuple[str, FromClause, tuple[ColumnElement[bool], ...]]] = [
        (name, table, (table.c.id == prefix.c.resource_id,)) for name, table in RECEIPT_HISTORY
    ]
    history_links += [
        (
            "investigation_history",
            InvestigationHistory.__table__,
            (
                InvestigationHistory.incident_id == prefix.c.resource_id,
                InvestigationHistory.kind == func.split_part(prefix.c.resource_type, "_", 1),
            ),
        ),
        ("positive_erasure_chunks", PositiveErasureChunk.__table__, ()),
    ]
    if through_sequence == 0:
        keys = [name for name, _, _ in history_links]
        keys.extend(name for name, _, _ in LEGACY_HISTORY)
        return dict.fromkeys(keys, 0)

    direct = [
        select(func.count())
        .select_from(
            prefix.join(
                history,
                and_(
                    history.c.tenant_id == prefix.c.tenant_id,
                    history.c.audit_id == prefix.c.id,
                    *indexed_links,
                ),
            )
        )
        .scalar_subquery()
        .label(name)
        for name, history, indexed_links in history_links
    ]
    legacy = (
        select(
            *(
                func.count()
                .filter(or_(prefix.c.action == action, prefix.c.resource_type == resource))
                .label(name)
                for name, action, resource in LEGACY_HISTORY
            )
        )
        .select_from(prefix)
        .subquery()
    )
    counts = session.execute(select(*direct, *legacy.c)).one()._mapping
    return {name: int(count) for name, count in counts.items()}
