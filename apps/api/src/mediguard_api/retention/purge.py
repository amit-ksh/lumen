"""Bounded, audited cleanup for explicitly approved source-retention runs."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import Table, delete, literal, or_, select, text, tuple_
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.db import Base, transaction
from mediguard_api.detection.models import RuleEvaluation, RuleTask
from mediguard_api.detection.temporal_models import FailureWindowAnchor, WindowAdmission
from mediguard_api.detection.worker import LeaseLost
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import (
    EvaluationJob,
    EventIdentityCandidate,
    IngestBatch,
    IngestResult,
    NetworkEvent,
)
from mediguard_api.retention.eligibility import has_evidence_pin, server_time
from mediguard_api.retention.models import RetentionRun
from mediguard_api.tenancy.repository import TenantScope

CHUNK_LIMIT = 500
ATTEMPT_LIMIT = 10
LEASE_PERIOD = timedelta(seconds=30)


@dataclass(frozen=True)
class Phase:
    table: Table
    counter: str

    def source_scope(self, tenant: UUID, sources: tuple[UUID, ...]) -> ColumnElement[bool]:
        owned = self.table.c.tenant_id == tenant
        if self.table is RuleEvaluation.__table__ or self.table is EventIdentityCandidate.__table__:
            source_events = select(NetworkEvent.id).where(
                NetworkEvent.tenant_id == tenant,
                NetworkEvent.source_session_id.in_(sources),
            )
            return owned & self.table.c.event_id.in_(source_events)
        return owned & self.table.c.source_session_id.in_(sources)

    def scope(self, run: RetentionRun) -> ColumnElement[bool]:
        return self.source_scope(run.tenant_id, (run.source_session_id,))

    def remaining(self, session: Session, run: RetentionRun) -> bool:
        return bool(
            session.scalar(
                select(select(literal(1)).select_from(self.table).where(self.scope(run)).exists())
            )
        )


def remove_chunk(
    session: Session, table: Table, tenant: UUID, predicate: ColumnElement[bool]
) -> int:
    """Remove one primary-key-ordered chunk inside the caller's guarded transaction."""
    keys = tuple(table.primary_key.columns)
    owned = table.c.tenant_id == tenant
    selected = (
        select(*keys)
        .where(owned, predicate)
        .order_by(*keys)
        .limit(CHUNK_LIMIT)
        .with_for_update()
        .cte("retention_chunk")
        .prefix_with("MATERIALIZED")
    )
    statement = (
        delete(table).where(owned, tuple_(*keys).in_(select(*selected.c))).returning(literal(1))
    )
    return len(session.scalars(statement).all())


def _phase(model: type[Base], counter: str) -> Phase:
    table = model.__table__
    assert isinstance(table, Table)
    return Phase(table, counter)


PHASES = (
    _phase(FailureWindowAnchor, "anchors_removed"),
    _phase(RuleEvaluation, "evaluations_removed"),
    _phase(RuleTask, "tasks_removed"),
    _phase(IngestResult, "results_removed"),
    _phase(WindowAdmission, "admissions_removed"),
    _phase(EventIdentityCandidate, "candidates_removed"),
    _phase(EvaluationJob, "jobs_removed"),
    _phase(IngestBatch, "batches_removed"),
    _phase(NetworkEvent, "events_removed"),
)


@dataclass(frozen=True)
class PurgeLease:
    scope: TenantScope
    run_id: UUID
    token: UUID
    version: int


class CleanupBlocked(Exception):
    """An invariant needs review before another attempt."""


def advance_version(row: RetentionRun) -> None:
    if row.version >= 2**63 - 1:
        raise ApiError(409, "version_limit", "Retention run requires version maintenance")
    row.version += 1


def set_cleanup_timeouts(session: Session) -> None:
    session.execute(
        text(
            "SELECT pg_catalog.set_config('statement_timeout', '3s', true), "
            "pg_catalog.set_config('lock_timeout', '1s', true), "
            "pg_catalog.set_config('transaction_timeout', '10s', true)"
        )
    ).one()


def _lock(session: Session, scope: TenantScope) -> None:
    set_cleanup_timeouts(session)
    lock_tenant(session, scope, write=True)


def _due(scope: TenantScope, now: datetime) -> ColumnElement[bool]:
    return (
        (RetentionRun.tenant_id == scope.tenant_id)
        & (RetentionRun.fenced_at <= now)
        & or_(
            (RetentionRun.state == "pending") & (RetentionRun.available_at <= now),
            (RetentionRun.state == "leased") & (RetentionRun.lease_until <= now),
        )
    )


def _failure_audit(session: Session, scope: TenantScope, row: RetentionRun) -> None:
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="system"),
        action="retention.retry_scheduled" if row.state == "pending" else "retention.failed",
        resource_type="retention_run",
        resource_id=row.id,
        request_id=uuid4(),
        metadata=AuditMetadata(
            fields_changed=("state", "version"),
            reason_code="retention_approved",
        ),
    )


def claim(
    engine: Engine, scope: TenantScope, clock: Callable[[], datetime]
) -> PurgeLease | Literal["attempts_exhausted"] | None:
    with transaction(engine) as session:
        set_cleanup_timeouts(session)
        # Idle tenants need no writer lock. Recheck after acquiring the lock.
        if not session.scalar(
            select(select(RetentionRun.id).where(_due(scope, server_time(clock()))).exists())
        ):
            return None
        lock_tenant(session, scope, write=True)
        now = server_time(clock())
        row = session.scalar(
            select(RetentionRun)
            .where(_due(scope, now))
            .order_by(RetentionRun.available_at, RetentionRun.fenced_at, RetentionRun.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if row is None:
            return None
        advance_version(row)
        if row.attempts >= ATTEMPT_LIMIT:
            row.state, row.error_code = "failed", "lease_attempts_exhausted"
            row.lease_token = row.lease_until = None
            _failure_audit(session, scope, row)
            return "attempts_exhausted"
        token = uuid4()
        row.state, row.lease_token, row.lease_until = "leased", token, now + LEASE_PERIOD
        row.attempts += 1
        return PurgeLease(scope, row.id, token, row.version)


def _leased(session: Session, lease: PurgeLease, now: datetime) -> RetentionRun:
    row = session.get(RetentionRun, (lease.scope.tenant_id, lease.run_id), with_for_update=True)
    if (
        row is None
        or row.state != "leased"
        or row.lease_token != lease.token
        or row.version != lease.version
        or row.lease_until is None
        or now >= row.lease_until
        or now < row.lease_until - LEASE_PERIOD
    ):
        raise LeaseLost
    return row


def _protect(session: Session, scope: TenantScope, row: RetentionRun) -> None:
    starts = session.scalars(
        select(AuditEvent.user_actor_id)
        .where(
            AuditEvent.tenant_id == scope.tenant_id,
            AuditEvent.action == "retention.started",
            AuditEvent.resource_type == "retention_run",
            AuditEvent.resource_id == row.id,
            AuditEvent.actor_type == "user",
        )
        .limit(2)
    ).all()
    if starts != [row.approved_by] or has_evidence_pin(session, scope, row.source_session_id):
        raise CleanupBlocked
    for model, terminal in ((EvaluationJob, "dispatched"), (RuleTask, "done")):
        if (
            session.scalar(
                select(model.id)
                .where(
                    model.tenant_id == scope.tenant_id,
                    model.source_session_id == row.source_session_id,
                    model.state != terminal,
                )
                .limit(1)
            )
            is not None
        ):
            raise CleanupBlocked


def complete(engine: Engine, lease: PurgeLease, clock: Callable[[], datetime]) -> int:
    with transaction(engine) as session:
        _lock(session, lease.scope)
        started = server_time(clock())
        row = _leased(session, lease, started)
        expires = row.lease_until
        assert expires is not None
        _protect(session, lease.scope, row)
        previous_phase = row.phase
        phase = PHASES[previous_phase]
        removed = remove_chunk(session, phase.table, row.tenant_id, phase.scope(row))
        remaining = phase.remaining(session, row)
        if remaining and not removed:
            raise CleanupBlocked
        next_phase = previous_phase if remaining else previous_phase + 1
        done = next_phase == len(PHASES)
        if done and any(target.remaining(session, row) for target in PHASES):
            raise CleanupBlocked
        finished = server_time(clock())
        if not started <= finished < expires:
            raise LeaseLost
        advance_version(row)
        row.phase = next_phase
        setattr(row, phase.counter, getattr(row, phase.counter) + removed)
        row.state = "done" if done else "pending"
        row.finished_at = finished if done else None
        row.attempts = 0
        row.available_at = finished
        row.lease_token = row.lease_until = row.error_code = None
        fields = ["state", "version"]
        if removed:
            fields.append(phase.counter)
        if row.phase != previous_phase:
            fields.append("phase")
        append_audit(
            session,
            lease.scope,
            actor=AuditActor(actor_type="system"),
            action="retention.completed" if done else "retention.progress",
            resource_type="retention_run",
            resource_id=row.id,
            request_id=uuid4(),
            metadata=AuditMetadata(
                fields_changed=tuple(fields),
                reason_code="retention_approved",
            ),
        )
        return removed


def _failed(
    engine: Engine, lease: PurgeLease, clock: Callable[[], datetime], *, retryable: bool
) -> str:
    try:
        with transaction(engine) as session:
            _lock(session, lease.scope)
            now = server_time(clock())
            row = _leased(session, lease, now)
            advance_version(row)
            retry = retryable and row.attempts < ATTEMPT_LIMIT
            row.state = "pending" if retry else "failed"
            row.error_code = "evaluation_failed"
            row.lease_token = row.lease_until = None
            row.available_at = now + timedelta(seconds=min(300, 2**row.attempts)) if retry else now
            _failure_audit(session, lease.scope, row)
            return "retry_scheduled" if retry else "failed"
    except LeaseLost:
        return "lease_lost"


def run_one(engine: Engine, scope: TenantScope, clock: Callable[[], datetime]) -> str:
    lease = claim(engine, scope, clock)
    if lease is None:
        return "idle"
    if lease == "attempts_exhausted":
        return lease
    try:
        complete(engine, lease, clock)
        return "progressed"
    except LeaseLost:
        return "lease_lost"
    except CleanupBlocked:
        return _failed(engine, lease, clock, retryable=False)
    except SQLAlchemyError:
        return _failed(engine, lease, clock, retryable=True)
