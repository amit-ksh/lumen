"""Review exact bounded removal targets from a retained positive-evidence approval."""

from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Table, select, text
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.detection.models import AlertMatch
from mediguard_api.detection.temporal_models import FailureWindowSnapshot, FailureWindowWitness
from mediguard_api.errors import ApiError
from mediguard_api.retention.models import PositiveEvidenceExpiry
from mediguard_api.retention.positive_expiry import (
    VerifiedPositiveExpiry,
    approval_audit,
    verified_retained_scope,
)
from mediguard_api.retention.positive_expiry_recovery import canonical_row, retained_rows_digest
from mediguard_api.retention.purge import PHASES
from mediguard_api.retention.recovery_record import RecoveryBlocked


@dataclass(frozen=True)
class PhaseCommitment:
    table: str
    rows: int
    sha256: str


@dataclass(frozen=True)
class ErasurePlan:
    scope: VerifiedPositiveExpiry
    retained_sha256: str
    phases: tuple[PhaseCommitment, ...]
    sha256: str


def targets(scope: VerifiedPositiveExpiry) -> tuple[tuple[Table, ColumnElement[bool]], ...]:
    tenant = scope.receipt.tenant_id
    sources = tuple(source for source, _ in scope.sources)
    alerts = tuple(alert for alert, _ in scope.alerts)
    selected = []
    for table, column, identifiers in (
        (AlertMatch.__table__, "alert_id", alerts),
        (FailureWindowWitness.__table__, "source_session_id", sources),
        (FailureWindowSnapshot.__table__, "source_session_id", sources),
    ):
        assert isinstance(table, Table)
        selected.append((table, (table.c.tenant_id == tenant) & table.c[column].in_(identifiers)))
    selected.extend((phase.table, phase.source_scope(tenant, sources)) for phase in PHASES)
    return tuple(selected)


def _commitment(session: Session, table: Table, predicate: ColumnElement[bool]) -> PhaseCommitment:
    # Chain rows so a bounded worker can later prove a removed prefix against the surviving suffix.
    digest = sha256(b"positive-evidence-erasure-phase-v1\0" + table.name.encode("ascii")).digest()
    count = 0
    query = (
        select(table).where(predicate).order_by(*table.primary_key).execution_options(yield_per=100)
    )
    with session.execute(query) as rows:
        for row in rows:
            digest = sha256(digest + canonical_row(tuple(row))).digest()
            count += 1
    return PhaseCommitment(table.name, count, digest.hex())


def review(context: AuthContext, expiry_id: UUID) -> ErasurePlan:
    require_admin(context)
    session, tenant_scope = context.session, context.identity.scope
    tenant = tenant_scope.tenant_id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    lock_tenant(session, tenant_scope, write=False)
    row = session.get(PositiveEvidenceExpiry, (tenant, expiry_id))
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    audit = approval_audit(session, tenant, expiry_id)
    if audit is None or not verify_chain(session, tenant_scope).valid:
        raise ApiError(
            503, "retention_erasure_unavailable", "Evidence removal review is unavailable"
        )
    try:
        scope = verified_retained_scope(session, row, audit)
        retained = retained_rows_digest(session, scope)
        phases = tuple(
            _commitment(session, table, predicate) for table, predicate in targets(scope)
        )
    except (ApiError, RecoveryBlocked, ValidationError):
        raise ApiError(
            503, "retention_erasure_unavailable", "Evidence removal review is unavailable"
        ) from None
    digest = sha256(
        canonical_row(
            (
                "positive-evidence-erasure-plan-v1",
                tenant,
                expiry_id,
                audit.entry_hash,
                retained,
                tuple((phase.table, phase.rows, phase.sha256) for phase in phases),
            )
        )
    ).hexdigest()
    return ErasurePlan(scope, retained, phases, digest)
