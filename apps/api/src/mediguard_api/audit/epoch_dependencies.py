"""Bind exact retained history to a tenant's verified audit prefix."""

import json
from hashlib import sha256

from sqlalchemy import String, and_, cast, func, literal, or_, select, union_all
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


MEMBERSHIP_LIMIT = 50_000

# Normalize the direct and legacy projections to the same shape. Empty strings
# and step zero denote columns that do not apply to the relationship category.
type Membership = tuple[str, str, int, str, int, str]


class DependencyLimitExceeded(ValueError):
    """The query found more relationships than a seal can safely represent."""


def dependency_proof(
    session: Session, scope: TenantScope, *, through_sequence: int
) -> tuple[dict[str, int], str]:
    if not 0 <= through_sequence <= 10_000:
        raise ValueError("Invalid audit prefix bound")

    prefix = (
        select(
            AuditEvent.tenant_id,
            AuditEvent.id,
            AuditEvent.sequence,
            AuditEvent.entry_hash,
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
    # Include the existing indexed resource relationships as well as the exact
    # tenant and audit ID. Chunk history already indexes tenant and audit ID.
    history_links: list[
        tuple[str, FromClause, str, ColumnElement[int], tuple[ColumnElement[bool], ...]]
    ] = [
        (name, table, "id", literal(0), (table.c.id == prefix.c.resource_id,))
        for name, table in RECEIPT_HISTORY
    ]
    history_links.extend(
        (
            (
                "investigation_history",
                InvestigationHistory.__table__,
                "id",
                literal(0),
                (
                    InvestigationHistory.incident_id == prefix.c.resource_id,
                    InvestigationHistory.kind == func.split_part(prefix.c.resource_type, "_", 1),
                ),
            ),
            (
                "positive_erasure_chunks",
                PositiveErasureChunk.__table__,
                "erasure_id",
                PositiveErasureChunk.__table__.c.step,
                (),
            ),
        )
    )
    keys = [name for name, *_ in history_links]
    keys.extend(name for name, _, _ in LEGACY_HISTORY)
    counts = dict.fromkeys(keys, 0)
    facts: list[Membership] = []
    if through_sequence:
        direct = [
            select(
                literal(name),
                cast(history.c[key], String),
                step,
                cast(prefix.c.id, String),
                prefix.c.sequence,
                literal(""),
            ).select_from(
                prefix.join(
                    history,
                    and_(
                        history.c.tenant_id == prefix.c.tenant_id,
                        history.c.audit_id == prefix.c.id,
                        *indexed_links,
                    ),
                )
            )
            for name, history, key, step, indexed_links in history_links
        ]
        legacy = [
            select(
                literal(name),
                literal(""),
                literal(0),
                literal(""),
                prefix.c.sequence,
                prefix.c.entry_hash,
            ).where(or_(prefix.c.action == action, prefix.c.resource_type == resource))
            for name, action, resource in LEGACY_HISTORY
        ]
        rows = session.execute(union_all(*direct, *legacy).limit(MEMBERSHIP_LIMIT + 1)).all()
        if len(rows) > MEMBERSHIP_LIMIT:
            raise DependencyLimitExceeded("Audit epoch dependency membership limit exceeded")
        for name, identifier, step, audit_id, sequence, entry_hash in rows:
            counts[name] += 1
            facts.append((name, identifier, step, audit_id, sequence, entry_hash))

    encoded = json.dumps(
        ["audit-epoch-dependencies-v1", str(scope.tenant_id), through_sequence, sorted(facts)],
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode("ascii")
    return counts, sha256(encoded).hexdigest()
