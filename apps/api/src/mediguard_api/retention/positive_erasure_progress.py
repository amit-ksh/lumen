"""Advance a verified positive-evidence erasure in one audited transaction."""

from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID, uuid4

from pydantic import Field, ValidationError
from sqlalchemy import Select, Table, and_, delete, func, or_, select, tuple_
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api.ai.jobs import purge_tenant as purge_assistance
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
from mediguard_api.db import transaction
from mediguard_api.errors import ApiError
from mediguard_api.investigations.models import InvestigationRetirement
from mediguard_api.retention import positive_erasure, signal_evidence
from mediguard_api.retention.investigation_recovery import retirement_binding
from mediguard_api.retention.models import PositiveErasureChunk, PositiveEvidenceErasure
from mediguard_api.retention.positive_erasure import ErasureReceipt, PhaseCommitment, PlanDigest
from mediguard_api.retention.positive_expiry import VerifiedPositiveExpiry, verified_scope
from mediguard_api.retention.positive_expiry_recovery import canonical_row, retained_rows_digest
from mediguard_api.retention.purge import CHUNK_LIMIT, set_cleanup_timeouts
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
    latest_audit: tuple[UUID, int, str] | None


@dataclass(frozen=True)
class VerifiedStage:
    receipt: ErasureReceipt
    scope: VerifiedPositiveExpiry
    journal: Journal


def _unavailable() -> ApiError:
    return ApiError(503, "erasure_progress_unavailable", "Evidence removal progress is unavailable")


def _sealed_cases(
    session: Session, scope: VerifiedPositiveExpiry, prior: tuple[CaseSeal, ...] | None = None
) -> tuple[CaseSeal, ...]:
    tenant = scope.receipt.tenant_id
    if scope.kind == "signal":
        return _sealed_signal(session, scope)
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


def _sealed_signal(session: Session, scope: VerifiedPositiveExpiry) -> tuple[CaseSeal, ...]:
    tenant = scope.receipt.tenant_id
    expiry = scope.receipt.id
    sealed = []
    for incident in scope.cases:
        marker = session.scalar(
            select(InvestigationRetirement).where(
                InvestigationRetirement.tenant_id == tenant,
                InvestigationRetirement.kind == "signal",
                InvestigationRetirement.incident_id == incident,
            )
        )
        audit = (
            session.scalar(
                select(AuditEvent).where(
                    AuditEvent.tenant_id == tenant,
                    AuditEvent.resource_id == marker.operation_id,
                    or_(
                        AuditEvent.action == INVESTIGATION_ERASURE_ACTION,
                        AuditEvent.resource_type == INVESTIGATION_ERASURE_RESOURCE,
                    ),
                )
            )
            if marker is not None
            else None
        )
        if marker is None or audit is None:
            raise _unavailable()
        binding = retirement_binding(session, marker, audit)
        sealed.append(
            CaseSeal(
                id=incident,
                detector_sha256=signal_evidence.detector_digest(session, tenant, incident, expiry),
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


def _chunk_events(tenant: UUID) -> Select[AuditEvent]:
    return select(AuditEvent).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == POSITIVE_CHUNK_ACTION,
            AuditEvent.resource_type == POSITIVE_CHUNK_RESOURCE,
        ),
    )


def journal_operations(session: Session, tenant: UUID) -> set[UUID]:
    stored = (
        select(PositiveErasureChunk.erasure_id)
        .where(PositiveErasureChunk.tenant_id == tenant)
        .distinct()
        .limit(AUDIT_ENTRY_LIMIT + 1)
    )
    audited = (
        _chunk_events(tenant)
        .with_only_columns(AuditEvent.resource_id)
        .distinct()
        .limit(AUDIT_ENTRY_LIMIT + 1)
    )
    return set(session.scalars(stored)) | set(session.scalars(audited))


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
        _chunk_events(tenant)
        .where(AuditEvent.resource_id == operation)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    if len(chunks) != len(events) or len(chunks) > AUDIT_ENTRY_LIMIT:
        raise _unavailable()
    if not chunks:
        return Journal(0, 0, 0, None, None, None)
    seal = ErasureSeal.model_validate(chunks[0].initial_seal)
    seal_digest = _seal_digest(seal)
    audits = {event.id: event for event in events}
    phase = prefix_rows = 0
    previous_sequence = authorized_sequence
    prefix_sha256 = latest_audit = None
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
        latest_audit = (audit.id, audit.sequence, audit.entry_hash)
        prefix_sha256 = row.prefix_sha256
        if finished:
            phase += 1
            prefix_rows = 0
            prefix_sha256 = None
    if audits:
        raise _unavailable()
    return Journal(len(chunks), phase, prefix_rows, prefix_sha256, seal, latest_audit)


def _scan_suffix(
    session: Session,
    table: Table,
    predicate: ColumnElement[bool],
    planned: PhaseCommitment,
    left: int,
    seed: bytes,
    selected_limit: int = 0,
) -> tuple[list[tuple[object, ...]], bytes]:
    keys = tuple(table.primary_key.columns)
    running = prefix = seed
    selected: list[tuple[object, ...]] = []
    query = (
        select(table)
        .where(predicate)
        .order_by(*keys)
        .limit(left + 1)
        .execution_options(yield_per=100)
    )
    count = 0
    with session.execute(query) as rows:
        for row in rows:
            running = positive_erasure.phase_hash(running, tuple(row))
            count += 1
            if count <= selected_limit:
                selected.append(tuple(row._mapping[key] for key in keys))
                prefix = running
    if count != left or running.hex() != planned.sha256:
        raise _unavailable()
    return selected, prefix


def _phase_seed(table: Table, prefix_sha256: str | None) -> bytes:
    if prefix_sha256 is None:
        return positive_erasure.phase_seed(table)
    return bytes.fromhex(prefix_sha256)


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
    seed = _phase_seed(table, journal.prefix_sha256)
    selected, prefix = _scan_suffix(session, table, owned & predicate, planned, left, seed, amount)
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


def _verified_stage(
    session: Session, row: PositiveEvidenceErasure, audit: AuditEvent | None
) -> VerifiedStage:
    try:
        receipt, approval, original_audit = positive_erasure.verified_authority(session, row, audit)
        assert audit is not None
        journal = _journal(session, receipt, audit.sequence)
        seal = journal.seal
        if seal is None:
            plan = positive_erasure.verify_original_plan(session, receipt, approval, original_audit)
            return VerifiedStage(receipt, plan.scope, journal)
        scope = verified_scope(session, approval, original_audit)
        if (
            retained_rows_digest(session, scope, preserved_only=True) != seal.preserved_sha256
            or _sealed_cases(session, scope, seal.cases) != seal.cases
        ):
            raise _unavailable()
        return VerifiedStage(receipt, scope, journal)
    except (RecoveryBlocked, ValidationError):
        raise _unavailable() from None


def _verified_targets(
    session: Session, stage: VerifiedStage
) -> tuple[tuple[Table, ColumnElement[bool]], ...]:
    targets = positive_erasure.targets(stage.scope)
    manifest = stage.receipt.phase_manifest
    if tuple(table.name for table, _ in targets) != tuple(phase.table for phase in manifest):
        raise _unavailable()
    if any(
        session.scalar(select(select(table).where(predicate).exists()))
        for table, predicate in targets[: stage.journal.phase]
    ):
        raise _unavailable()
    return targets


def verify_stage(
    session: Session, row: PositiveEvidenceErasure, audit: AuditEvent | None
) -> VerifiedStage:
    """Verify all phases under a stable tenant read or an offline snapshot."""
    stage = _verified_stage(session, row, audit)
    journal = stage.journal
    if journal.seal is not None:
        targets = _verified_targets(session, stage)
        for phase in range(journal.phase, len(targets)):
            table, predicate = targets[phase]
            planned = stage.receipt.phase_manifest[phase]
            current = phase == journal.phase
            left = planned.rows - (journal.prefix_rows if current else 0)
            seed = _phase_seed(table, journal.prefix_sha256 if current else None)
            _scan_suffix(session, table, predicate, planned, left, seed)
    return stage


def pending(scope: TenantScope) -> ColumnElement[bool]:
    row, chunk = PositiveEvidenceErasure, PositiveErasureChunk
    finished = (
        select(chunk.step)
        .join(
            AuditEvent,
            and_(AuditEvent.tenant_id == chunk.tenant_id, AuditEvent.id == chunk.audit_id),
        )
        .where(
            chunk.tenant_id == row.tenant_id,
            chunk.erasure_id == row.id,
            chunk.phase == func.jsonb_array_length(row.phase_manifest) - 1,
            chunk.finished_phase.is_(True),
            AuditEvent.actor_type == "system",
            AuditEvent.action == POSITIVE_CHUNK_ACTION,
            AuditEvent.resource_type == POSITIVE_CHUNK_RESOURCE,
            AuditEvent.resource_id == row.id,
        )
        .exists()
    )
    return (row.tenant_id == scope.tenant_id) & ~finished


@dataclass(frozen=True)
class Dispatch:
    progressed: bool = False
    blocked: frozenset[UUID] = frozenset()
    unverified_tenant: bool = False


def run_one(engine: Engine, scope: TenantScope, blocked: set[UUID]) -> Dispatch:
    row = PositiveEvidenceErasure
    ready = select(row.id).where(pending(scope), row.id.not_in(blocked))
    try:
        with transaction(engine) as session:
            set_cleanup_timeouts(session)
            if not session.scalar(select(ready.exists())):
                return Dispatch()
            lock_tenant(session, scope, write=True)
            chain = verify_chain(session, scope)
            if not chain.valid:
                return Dispatch(unverified_tenant=True)
            candidates = session.scalars(
                ready.order_by(row.authorized_at, row.id).limit(AUDIT_ENTRY_LIMIT)
            ).all()
            refused: set[UUID] = set()
            for operation in candidates:
                try:
                    with session.begin_nested():
                        _advance(session, scope, operation, None, chain.checked_count)
                except (ApiError, IntegrityError):
                    refused.add(operation)
                else:
                    return Dispatch(True, frozenset(refused))
            return Dispatch(blocked=frozenset(refused))
    except OperationalError as error:
        if getattr(error.orig, "sqlstate", None) == "55P03":
            return Dispatch()
        raise


def advance(
    session: Session, scope: TenantScope, operation_id: UUID, *, expected_step: int
) -> Progress:
    """Run one exact chunk. The caller owns the outer commit."""
    try:
        with session.begin_nested():
            set_cleanup_timeouts(session)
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
    expected_step: int | None,
    audit_count: int,
) -> Progress:
    tenant = tenant_scope.tenant_id
    row = session.get(PositiveEvidenceErasure, (tenant, operation))
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    audit = positive_erasure.authorization_audit(session, tenant, operation)
    stage = _verified_stage(session, row, audit)
    receipt, scope, journal = stage.receipt, stage.scope, stage.journal
    if expected_step is not None and expected_step != journal.step:
        raise ApiError(409, "erasure_step_conflict", "Evidence removal progress changed")
    targets = _verified_targets(session, stage)
    if journal.phase == len(targets):
        return Progress(journal.step, journal.phase, 0)
    if audit_count >= AUDIT_ENTRY_LIMIT:
        raise _unavailable()

    seal = journal.seal
    if seal is None:
        try:
            seal = ErasureSeal(
                preserved_sha256=retained_rows_digest(session, scope, preserved_only=True),
                cases=_sealed_cases(session, scope),
            )
        except (RecoveryBlocked, ValidationError):
            raise _unavailable() from None
    # Cached assistance may carry minimized facts about the erased cases (ADR-0063).
    purge_assistance(session, tenant_scope)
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
