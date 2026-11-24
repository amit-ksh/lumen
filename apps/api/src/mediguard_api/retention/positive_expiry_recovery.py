"""Verify the authorized, still-retained positive evidence in a recovery snapshot."""

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from ipaddress import IPv4Address, IPv6Address
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Table, and_, or_, select
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import POSITIVE_EXPIRY_ACTION, POSITIVE_EXPIRY_RESOURCE
from mediguard_api.detection.models import (
    AlertMatch,
    IncidentAlert,
    NetworkAlert,
    NetworkIncident,
    RuleEvaluation,
    RuleTask,
)
from mediguard_api.detection.temporal_models import (
    FailureWindowAnchor,
    FailureWindowSnapshot,
    FailureWindowWitness,
    SourceWindowClock,
    WindowAdmission,
)
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import (
    EvaluationJob,
    EventIdentityCandidate,
    IngestBatch,
    IngestResult,
    NetworkEvent,
)
from mediguard_api.retention import signal_targets
from mediguard_api.retention.models import PositiveEvidenceExpiry
from mediguard_api.retention.positive_expiry import (
    VerifiedPositiveExpiry,
    verified_retained_scope,
    verified_scope,
)
from mediguard_api.retention.recovery_record import AUDIT_ENTRY_LIMIT, RecoveryBlocked
from mediguard_api.sources.models import SourceCompletion, SourceSession

MISMATCH = "positive_evidence_expiry_mismatch"
MISSING = "missing_positive_evidence_expiry"
LEGACY = "positive_evidence_expiry_record_required"


def _scalar(value: object) -> str:
    if isinstance(value, datetime) and value.utcoffset() is not None:
        return value.astimezone(UTC).isoformat(timespec="microseconds")
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (UUID, IPv4Address, IPv6Address)):
        return str(value)
    raise RecoveryBlocked(MISMATCH)


def canonical_row(values: tuple[object, ...]) -> bytes:
    return json.dumps(values, ensure_ascii=True, separators=(",", ":"), default=_scalar).encode(
        "ascii"
    )


def retained_rows_digest(
    session: Session, scope: VerifiedPositiveExpiry, *, preserved_only: bool = False
) -> str:
    tenant = scope.receipt.tenant_id
    if scope.kind == "signal":
        return _signal_rows_digest(session, scope, preserved_only=preserved_only)
    sources = [source for source, _ in scope.sources]
    alerts = [alert for alert, _ in scope.alerts]
    # Keep the portable record compact and independent of database timezone.
    digest = sha256(
        b"positive-evidence-preserved-rows-v1\n"
        if preserved_only
        else b"positive-evidence-retained-rows-v1\n"
    )
    tables = (
        (SourceSession, "id", sources),
        (SourceCompletion, "source_session_id", sources),
        (SourceWindowClock, "source_session_id", sources),
        (NetworkEvent, "source_session_id", sources),
        (IngestBatch, "source_session_id", sources),
        (IngestResult, "source_session_id", sources),
        (EvaluationJob, "source_session_id", sources),
        (RuleTask, "source_session_id", sources),
        (WindowAdmission, "source_session_id", sources),
        (FailureWindowAnchor, "source_session_id", sources),
        (FailureWindowSnapshot, "source_session_id", sources),
        (FailureWindowWitness, "source_session_id", sources),
        (NetworkAlert, "id", alerts),
        (AlertMatch, "alert_id", alerts),
        (IncidentAlert, "incident_id", scope.cases),
        (NetworkIncident, "id", scope.cases),
    )
    evaluation = RuleEvaluation.__table__
    task = RuleTask.__table__
    assert isinstance(evaluation, Table)
    statements = []
    for model, key, ids in tables:
        table = model.__table__
        assert isinstance(table, Table)
        statement = select(table).where(table.c.tenant_id == tenant, table.c[key].in_(ids))
        statements.append((table, statement))
    statements.append(
        (
            evaluation,
            select(evaluation)
            .join(task, and_(task.c.tenant_id == tenant, task.c.id == evaluation.c.task_id))
            .where(evaluation.c.tenant_id == tenant, task.c.source_session_id.in_(sources)),
        )
    )
    candidate, event = EventIdentityCandidate.__table__, NetworkEvent.__table__
    assert isinstance(candidate, Table)
    statements.append(
        (
            candidate,
            select(candidate)
            .join(event, and_(event.c.tenant_id == tenant, event.c.id == candidate.c.event_id))
            .where(candidate.c.tenant_id == tenant, event.c.source_session_id.in_(sources)),
        )
    )
    preserved = {
        "source_sessions",
        "source_completions",
        "source_window_clocks",
        "network_alerts",
        "incident_alerts",
        "network_incidents",
    }
    for table, statement in statements:
        if preserved_only and table.name not in preserved:
            continue
        digest.update(table.name.encode("ascii") + b"\0")
        with session.execute(
            statement.order_by(*table.primary_key).execution_options(yield_per=100)
        ) as rows:
            for row in rows:
                digest.update(canonical_row(tuple(row)) + b"\n")
    return digest.hexdigest()


def _signal_rows_digest(
    session: Session, scope: VerifiedPositiveExpiry, *, preserved_only: bool
) -> str:
    digest = sha256(
        b"signal-evidence-preserved-rows-v1\n"
        if preserved_only
        else b"signal-evidence-retained-rows-v1\n"
    )
    statements = [
        *signal_targets.preserved(scope),
        *(() if preserved_only else signal_targets.erasable(scope)),
    ]
    for table, predicate in statements:
        digest.update(table.name.encode("ascii") + b"\0")
        with session.execute(
            select(table)
            .where(predicate)
            .order_by(*table.primary_key)
            .execution_options(yield_per=100)
        ) as rows:
            for row in rows:
                digest.update(canonical_row(tuple(row)) + b"\n")
    return digest.hexdigest()


def expiry_evidence(
    session: Session, tenant: UUID, *, verified_retained_digests: Mapping[UUID, str] | None = None
) -> dict[UUID, tuple[object, ...]]:
    entries = session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == tenant,
            or_(
                AuditEvent.action == POSITIVE_EXPIRY_ACTION,
                AuditEvent.resource_type == POSITIVE_EXPIRY_RESOURCE,
            ),
        )
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    rows = session.scalars(
        select(PositiveEvidenceExpiry)
        .where(PositiveEvidenceExpiry.tenant_id == tenant)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    audit = {event.resource_id: event for event in entries}
    if (
        len(audit) != len(entries)
        or len(audit) > AUDIT_ENTRY_LIMIT
        or len(rows) > AUDIT_ENTRY_LIMIT
        or audit.keys() != {row.id for row in rows}
    ):
        raise RecoveryBlocked(MISMATCH)
    sealed = verified_retained_digests or {}
    if sealed.keys() - audit.keys():
        raise RecoveryBlocked(MISMATCH)
    bindings: dict[UUID, tuple[object, ...]] = {}
    for row in rows:
        entry = audit[row.id]
        try:
            if row.id in sealed:
                verified_scope(session, row, entry)
                retained = sealed[row.id]
            else:
                scope = verified_retained_scope(session, row, entry)
                retained = retained_rows_digest(session, scope)
        except (ApiError, ValidationError):
            raise RecoveryBlocked(MISMATCH) from None
        bindings[row.id] = (row.id, entry.id, entry.sequence, entry.entry_hash, retained)
    return bindings
