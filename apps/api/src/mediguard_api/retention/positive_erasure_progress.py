"""Advance a verified positive-evidence erasure in one audited transaction."""

from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID, uuid4

from pydantic import Field, ValidationError
from sqlalchemy import Table, and_, delete, or_, select, text, tuple_
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    INVESTIGATION_ERASURE_ACTION,
    INVESTIGATION_ERASURE_RESOURCE,
    POSITIVE_CHUNK_ACTION,
    POSITIVE_CHUNK_RESOURCE,
    AuditActor,
    AuditMetadata,
    append_audit,
    hash_entry,
    verify_chain,
)
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.investigations.models import InvestigationRetirement
from mediguard_api.retention import positive_erasure
from mediguard_api.retention.investigation_recovery import retirement_binding
from mediguard_api.retention.models import PositiveErasureChunk, PositiveEvidenceErasure
from mediguard_api.retention.positive_erasure import ErasureReceipt, PhaseCommitment, PlanDigest
from mediguard_api.retention.positive_expiry import VerifiedPositiveExpiry, verified_scope
from mediguard_api.retention.positive_expiry_recovery import canonical_row, retained_rows_digest
from mediguard_api.retention.purge import CHUNK_LIMIT
from mediguard_api.retention.recovery_record import AUDIT_ENTRY_LIMIT, RecoveryBlocked
from mediguard_api.retention.schemas import RetentionView
from mediguard_api.tenancy.repository import TenantScope


class CaseSeal(RetentionView):
    id: UUID
    detector_sha256: PlanDigest
    binding_sha256: PlanDigest


class ErasureSeal(RetentionView):
    preserved_sha256: PlanDigest
    cases: tuple[CaseSeal, ...] = Field(min_length=1, max_length=10_000)


@dataclass(frozen=True)
class Progress:
    step: int
    next_phase: int
    removed: int


@dataclass(frozen=True)
class Journal:
    step: int
    phase: int
    prefix_rows: int
    prefix_sha256: str | None
    seal: ErasureSeal | None


def _unavailable() -> ApiError:
    return ApiError(503, "erasure_progress_unavailable", "Evidence removal progress is unavailable")


def _sealed_cases(
    session: Session, scope: VerifiedPositiveExpiry, prior: tuple[CaseSeal, ...] | None = None
) -> tuple[CaseSeal, ...]:
    tenant = scope.receipt.tenant_id
    marker = InvestigationRetirement
    rows = session.execute(
        select(marker, AuditEvent)
        .join(
            AuditEvent,
            and_(AuditEvent.tenant_id == tenant, AuditEvent.resource_id == marker.operation_id),
        )
        .where(
            marker.tenant_id == tenant,
            marker.kind == "network",
            marker.incident_id.in_(scope.cases),
            or_(
                AuditEvent.action == INVESTIGATION_ERASURE_ACTION,
                AuditEvent.resource_type == INVESTIGATION_ERASURE_RESOURCE,
            ),
        )
        .order_by(marker.incident_id)
        .limit(len(scope.cases) + 1)
    ).all()
    if tuple(item.incident_id for item, _ in rows) != scope.cases:
        raise _unavailable()
    expected = {item.id: item.detector_sha256 for item in prior or ()}
    if prior is not None and tuple(item.id for item in prior) != scope.cases:
        raise _unavailable()
    sealed = []
    for item, audit in rows:
        binding = retirement_binding(
            session, item, audit, verified_detector=expected.get(item.incident_id)
        )
        detector = binding[-1]
        if not isinstance(detector, str):
            raise _unavailable()
        sealed.append(
            CaseSeal(
                id=item.incident_id,
                detector_sha256=detector,
                binding_sha256=sha256(canonical_row(binding)).hexdigest(),
            )
        )
    return tuple(sealed)


def _seal_digest(seal: ErasureSeal) -> str:
    return sha256(
        canonical_row(
            (
                seal.preserved_sha256,
                tuple((case.id, case.detector_sha256, case.binding_sha256) for case in seal.cases),
            )
        )
    ).hexdigest()


def _metadata(chunk: PositiveErasureChunk, seal_digest: str) -> AuditMetadata:
    encoded = canonical_row(
        (
            "positive-evidence-erasure-chunk-v1",
            chunk.tenant_id,
            chunk.erasure_id,
            chunk.step,
            chunk.phase,
            chunk.removed_rows,
            chunk.prefix_rows,
            chunk.prefix_sha256,
            chunk.finished_phase,
            seal_digest,
        )
    )
    return AuditMetadata(
        reason_code="retention_approved",
        positive_evidence_erasure_sha256=sha256(encoded).hexdigest(),
    )


def _journal(session: Session, receipt: ErasureReceipt, authorized_sequence: int) -> Journal:
    tenant, operation = receipt.tenant_id, receipt.id
    chunks = session.scalars(
        select(PositiveErasureChunk)
        .where(
            PositiveErasureChunk.tenant_id == tenant,
            PositiveErasureChunk.erasure_id == operation,
        )
        .order_by(PositiveErasureChunk.step)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    events = session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.resource_id == operation,
            or_(
                AuditEvent.action == POSITIVE_CHUNK_ACTION,
                AuditEvent.resource_type == POSITIVE_CHUNK_RESOURCE,
            ),
        )
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    if len(chunks) != len(events) or len(chunks) > AUDIT_ENTRY_LIMIT:
        raise _unavailable()
    if not chunks:
        return Journal(0, 0, 0, None, None)
    seal = ErasureSeal.model_validate(chunks[0].initial_seal)
    seal_digest = _seal_digest(seal)
    audits = {event.id: event for event in events}
    phase = prefix_rows = 0
    previous_sequence = authorized_sequence
    prefix_sha256 = None
    for step, row in enumerate(chunks, start=1):
        audit = audits.pop(row.audit_id, None)
        if row.step != step or row.phase != phase or phase >= len(receipt.phase_manifest):
            raise _unavailable()
        planned = receipt.phase_manifest[phase]
        amount = min(CHUNK_LIMIT, planned.rows - prefix_rows)
        prefix_rows += amount
        finished = prefix_rows == planned.rows
        if (
            row.removed_rows != amount
            or row.prefix_rows != prefix_rows
            or row.finished_phase != finished
            or (finished and row.prefix_sha256 != planned.sha256)
            or audit is None
            or audit.sequence <= previous_sequence
            or audit.actor_type != "system"
            or audit.user_actor_id is not None
            or audit.action != POSITIVE_CHUNK_ACTION
            or audit.resource_type != POSITIVE_CHUNK_RESOURCE
            or audit.entry_hash != hash_entry(audit)
            or audit.details
            != _metadata(row, seal_digest).model_dump(mode="json", exclude_none=True)
        ):
            raise _unavailable()
        previous_sequence = audit.sequence
        prefix_sha256 = row.prefix_sha256
        if finished:
            phase += 1
            prefix_rows = 0
            prefix_sha256 = None
    if audits:
        raise _unavailable()
    return Journal(len(chunks), phase, prefix_rows, prefix_sha256, seal)


def _remove_verified_prefix(
    session: Session,
    tenant: UUID,
    table: Table,
    predicate: ColumnElement[bool],
    planned: PhaseCommitment,
    journal: Journal,
) -> tuple[int, str]:
    owned = table.c.tenant_id == tenant
    keys = tuple(table.primary_key.columns)
    left = planned.rows - journal.prefix_rows
    amount = min(CHUNK_LIMIT, left)
    seed = (
        bytes.fromhex(journal.prefix_sha256)
        if journal.prefix_sha256
        else positive_erasure.phase_seed(table)
    )
    running = prefix = seed
    selected: list[tuple[object, ...]] = []
    query = (
        select(table)
        .where(owned, predicate)
        .order_by(*keys)
        .limit(left + 1)
        .execution_options(yield_per=100)
    )
    count = 0
    with session.execute(query) as rows:
        for row in rows:
            running = positive_erasure.phase_hash(running, tuple(row))
            count += 1
            if count <= amount:
                selected.append(tuple(row._mapping[key] for key in keys))
                prefix = running
    if count != left or running.hex() != planned.sha256:
        raise _unavailable()
    if selected:
        deleted = {
            tuple(row._mapping[key] for key in keys): tuple(row)
            for row in session.execute(
                delete(table)
                .where(owned, predicate, tuple_(*keys).in_(selected))
                .returning(*table.c)
            )
        }
        if len(deleted) != amount or any(key not in deleted for key in selected):
            raise _unavailable()
        actual = seed
        for key in selected:
            actual = positive_erasure.phase_hash(actual, deleted[key])
        if actual != prefix:
            raise _unavailable()
    return amount, prefix.hex()


def advance(
    session: Session, scope: TenantScope, operation_id: UUID, *, expected_step: int
) -> Progress:
    """Run one exact chunk. The caller owns the outer commit."""
    try:
        with session.begin_nested():
            session.execute(text("SET LOCAL statement_timeout = '3s'"))
            session.execute(text("SET LOCAL lock_timeout = '1s'"))
            session.execute(text("SET LOCAL transaction_timeout = '10s'"))
            lock_tenant(session, scope, write=True)
            chain = verify_chain(session, scope)
            if not chain.valid:
                raise _unavailable()
            return _advance(session, scope, operation_id, expected_step, chain.checked_count)
    except OperationalError as error:
        if getattr(error.orig, "sqlstate", None) == "55P03":
            raise ApiError(
                409, "erasure_lock_busy", "Evidence removal is waiting for another transaction"
            ) from None
        raise


def _advance(
    session: Session,
    tenant_scope: TenantScope,
    operation: UUID,
    expected_step: int,
    audit_count: int,
) -> Progress:
    tenant = tenant_scope.tenant_id
    row = session.get(PositiveEvidenceErasure, (tenant, operation))
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    audit = positive_erasure.authorization_audit(session, tenant, operation)
    try:
        receipt, approval, original_audit = positive_erasure.verified_authority(session, row, audit)
        assert audit is not None
        journal = _journal(session, receipt, audit.sequence)
        scope = verified_scope(session, approval, original_audit)
        seal = journal.seal
        if seal is None:
            positive_erasure.verify_original_plan(session, receipt, approval, original_audit)
            seal = ErasureSeal(
                preserved_sha256=retained_rows_digest(session, scope, preserved_only=True),
                cases=_sealed_cases(session, scope),
            )
        elif (
            retained_rows_digest(session, scope, preserved_only=True) != seal.preserved_sha256
            or _sealed_cases(session, scope, seal.cases) != seal.cases
        ):
            raise _unavailable()
    except (RecoveryBlocked, ValidationError):
        raise _unavailable() from None
    if expected_step != journal.step:
        raise ApiError(409, "erasure_step_conflict", "Evidence removal progress changed")
    targets = positive_erasure.targets(scope)
    if tuple(table.name for table, _ in targets) != tuple(
        phase.table for phase in receipt.phase_manifest
    ):
        raise _unavailable()
    if any(
        session.scalar(select(select(table).where(predicate).exists()))
        for table, predicate in targets[: journal.phase]
    ):
        raise _unavailable()
    if journal.phase == len(targets):
        return Progress(journal.step, journal.phase, 0)
    if audit_count >= AUDIT_ENTRY_LIMIT:
        raise _unavailable()

    table, predicate = targets[journal.phase]
    planned = receipt.phase_manifest[journal.phase]
    amount, prefix = _remove_verified_prefix(session, tenant, table, predicate, planned, journal)
    prefix_rows = journal.prefix_rows + amount
    finished = prefix_rows == planned.rows
    chunk = PositiveErasureChunk(
        tenant_id=tenant,
        erasure_id=operation,
        step=journal.step + 1,
        phase=journal.phase,
        removed_rows=amount,
        prefix_rows=prefix_rows,
        prefix_sha256=prefix,
        finished_phase=finished,
        initial_seal=seal.model_dump(mode="json") if journal.step == 0 else None,
    )
    event = append_audit(
        session,
        tenant_scope,
        actor=AuditActor(actor_type="system"),
        action=POSITIVE_CHUNK_ACTION,
        resource_type=POSITIVE_CHUNK_RESOURCE,
        resource_id=operation,
        request_id=uuid4(),
        metadata=_metadata(chunk, _seal_digest(seal)),
    )
    chunk.audit_id = event.id
    session.add(chunk)
    session.flush()
    return Progress(chunk.step, journal.phase + int(finished), amount)
