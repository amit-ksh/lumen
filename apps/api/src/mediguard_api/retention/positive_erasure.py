"""Review exact bounded removal targets from a retained positive-evidence approval."""

from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import Select, Table, or_, select, text
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    POSITIVE_CHUNK_ACTION,
    POSITIVE_CHUNK_RESOURCE,
    POSITIVE_ERASURE_ACTION,
    POSITIVE_ERASURE_RESOURCE,
    AuditActor,
    AuditMetadata,
    append_audit,
    hash_entry,
    verify_chain,
)
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.schemas import RequestContract
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.detection.models import AlertMatch
from mediguard_api.detection.temporal_models import FailureWindowSnapshot, FailureWindowWitness
from mediguard_api.errors import ApiError
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.models import (
    PositiveErasureChunk,
    PositiveEvidenceErasure,
    PositiveEvidenceExpiry,
)
from mediguard_api.retention.positive_expiry import (
    VerifiedPositiveExpiry,
    approval_audit,
    verified_retained_scope,
)
from mediguard_api.retention.positive_expiry_recovery import canonical_row, retained_rows_digest
from mediguard_api.retention.purge import PHASES
from mediguard_api.retention.recovery_record import AUDIT_ENTRY_LIMIT, RecoveryBlocked
from mediguard_api.retention.schemas import RetentionView

MISMATCH = "positive_evidence_erasure_mismatch"
MISSING = "missing_positive_evidence_erasure"
LEGACY = "positive_evidence_erasure_record_required"
PlanDigest = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]


class PhaseCommitment(RetentionView):
    table: str = Field(strict=True, pattern=r"^[a-z_]{1,48}$")
    rows: int = Field(strict=True, ge=0, le=2**63 - 1)
    sha256: PlanDigest


class ErasureAuthorization(RequestContract):
    confirm_erasure: Literal[True]
    operation_id: UUID
    plan_sha256: PlanDigest

    @field_validator("confirm_erasure", mode="before")
    @classmethod
    def explicit_consent(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Evidence removal requires explicit confirmation")
        return value


class ErasureReceipt(RetentionView):
    model_config = ConfigDict(from_attributes=True)

    tenant_id: UUID
    id: UUID
    expiry_id: UUID
    authorized_by: UUID
    authorized_at: AwareDatetime
    plan_sha256: PlanDigest
    retained_sha256: PlanDigest
    phase_manifest: tuple[PhaseCommitment, ...] = Field(min_length=12, max_length=12)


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


def phase_seed(table: Table) -> bytes:
    return sha256(b"positive-evidence-erasure-phase-v1\0" + table.name.encode("ascii")).digest()


def phase_hash(digest: bytes, row: tuple[object, ...]) -> bytes:
    return sha256(digest + canonical_row(row)).digest()


def _commitment(session: Session, table: Table, predicate: ColumnElement[bool]) -> PhaseCommitment:
    # Chain rows so a bounded worker can later prove a removed prefix against the surviving suffix.
    digest = phase_seed(table)
    count = 0
    query = (
        select(table).where(predicate).order_by(*table.primary_key).execution_options(yield_per=100)
    )
    with session.execute(query) as rows:
        for row in rows:
            digest = phase_hash(digest, tuple(row))
            count += 1
    return PhaseCommitment(table=table.name, rows=count, sha256=digest.hex())


def _unavailable() -> ApiError:
    return ApiError(503, "retention_erasure_unavailable", "Evidence removal review is unavailable")


def _approval(
    session: Session, tenant: UUID, expiry_id: UUID
) -> tuple[PositiveEvidenceExpiry, AuditEvent]:
    row = session.get(PositiveEvidenceExpiry, (tenant, expiry_id))
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    audit = approval_audit(session, tenant, expiry_id)
    if audit is None:
        raise _unavailable()
    return row, audit


def _plan(session: Session, row: PositiveEvidenceExpiry, audit: AuditEvent) -> ErasurePlan:
    try:
        scope = verified_retained_scope(session, row, audit)
        retained = retained_rows_digest(session, scope)
        phases = tuple(
            _commitment(session, table, predicate) for table, predicate in targets(scope)
        )
    except (ApiError, RecoveryBlocked, ValidationError):
        raise _unavailable() from None
    digest = sha256(
        canonical_row(
            (
                "positive-evidence-erasure-plan-v1",
                row.tenant_id,
                row.id,
                audit.entry_hash,
                retained,
                tuple((phase.table, phase.rows, phase.sha256) for phase in phases),
            )
        )
    ).hexdigest()
    return ErasurePlan(scope, retained, phases, digest)


def _metadata(receipt: ErasureReceipt) -> AuditMetadata:
    encoded = canonical_row(
        (
            "positive-evidence-erasure-authorization-v1",
            receipt.tenant_id,
            receipt.id,
            receipt.expiry_id,
            receipt.authorized_by,
            receipt.authorized_at,
            receipt.plan_sha256,
            receipt.retained_sha256,
            tuple((phase.table, phase.rows, phase.sha256) for phase in receipt.phase_manifest),
        )
    )
    return AuditMetadata(
        reason_code="retention_approved",
        positive_evidence_erasure_sha256=sha256(encoded).hexdigest(),
    )


def _audit_query(tenant: UUID) -> Select[AuditEvent]:
    return select(AuditEvent).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == POSITIVE_ERASURE_ACTION,
            AuditEvent.resource_type == POSITIVE_ERASURE_RESOURCE,
        ),
    )


def authorization_audit(session: Session, tenant: UUID, identifier: UUID) -> AuditEvent | None:
    entries = session.scalars(
        _audit_query(tenant).where(AuditEvent.resource_id == identifier).limit(2)
    ).all()
    if len(entries) > 1:
        raise _unavailable()
    return entries[0] if entries else None


def verified_authority(
    session: Session, row: PositiveEvidenceErasure, audit: AuditEvent | None
) -> tuple[ErasureReceipt, PositiveEvidenceExpiry, AuditEvent]:
    try:
        result = ErasureReceipt.model_validate(row)
    except ValidationError:
        raise _unavailable() from None
    approval, original_audit = _approval(session, row.tenant_id, row.expiry_id)
    if (
        audit is None
        or audit.tenant_id != row.tenant_id
        or audit.id != row.audit_id
        or audit.action != POSITIVE_ERASURE_ACTION
        or audit.resource_type != POSITIVE_ERASURE_RESOURCE
        or audit.resource_id != result.id
        or audit.actor_type != "user"
        or audit.user_actor_id != result.authorized_by
        or audit.sequence <= original_audit.sequence
        or audit.entry_hash != hash_entry(audit)
        or result.authorized_at < approval.approved_at
        or audit.details != _metadata(result).model_dump(mode="json", exclude_none=True)
    ):
        raise _unavailable()
    return result, approval, original_audit


def verify_original_plan(
    session: Session,
    result: ErasureReceipt,
    approval: PositiveEvidenceExpiry,
    original_audit: AuditEvent,
) -> ErasurePlan:
    plan = _plan(session, approval, original_audit)
    if (
        not compare_digest(result.plan_sha256, plan.sha256)
        or result.retained_sha256 != plan.retained_sha256
        or result.phase_manifest != plan.phases
    ):
        raise _unavailable()
    return plan


def _verified_receipt(
    session: Session, row: PositiveEvidenceErasure, audit: AuditEvent | None
) -> ErasureReceipt:
    result, approval, original_audit = verified_authority(session, row, audit)
    verify_original_plan(session, result, approval, original_audit)
    return result


def _guard(context: AuthContext, *, write: bool) -> UUID:
    require_admin(context)
    scope, session = context.identity.scope, context.session
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    lock_tenant(session, scope, write=write)
    if not verify_chain(session, scope).valid:
        raise _unavailable()
    return scope.tenant_id


def review(context: AuthContext, expiry_id: UUID) -> ErasurePlan:
    tenant = _guard(context, write=False)
    return _plan(context.session, *_approval(context.session, tenant, expiry_id))


def receipt(context: AuthContext, operation_id: UUID) -> ErasureReceipt:
    tenant = _guard(context, write=False)
    row = context.session.get(PositiveEvidenceErasure, (tenant, operation_id))
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return _verified_receipt(
        context.session, row, authorization_audit(context.session, tenant, operation_id)
    )


def authorize(
    context: AuthContext, expiry_id: UUID, request: ErasureAuthorization, request_id: UUID
) -> ErasureReceipt:
    tenant = _guard(context, write=True)
    actor, session = context.identity.user.id, context.session
    prior = session.get(PositiveEvidenceErasure, (tenant, request.operation_id))
    previous_audit = authorization_audit(session, tenant, request.operation_id)
    if prior is not None:
        if (
            prior.expiry_id != expiry_id
            or prior.authorized_by != actor
            or not compare_digest(prior.plan_sha256, request.plan_sha256)
        ):
            raise ApiError(
                409, "operation_conflict", "Removal authorization conflicts with prior intent"
            )
        return _verified_receipt(session, prior, previous_audit)
    if previous_audit is not None:
        raise _unavailable()

    approval, original_audit = _approval(session, tenant, expiry_id)
    if (
        session.scalar(
            select(PositiveEvidenceErasure.id).where(
                PositiveEvidenceErasure.tenant_id == tenant,
                PositiveEvidenceErasure.expiry_id == expiry_id,
            )
        )
        is not None
    ):
        raise ApiError(409, "erasure_already_authorized", "Evidence removal was already authorized")
    plan = _plan(session, approval, original_audit)
    if not compare_digest(plan.sha256, request.plan_sha256):
        raise ApiError(409, "erasure_review_conflict", "The evidence removal review changed")
    now = server_time(context.runtime.clock())
    if now < approval.approved_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    result = ErasureReceipt(
        tenant_id=tenant,
        id=request.operation_id,
        expiry_id=expiry_id,
        authorized_by=actor,
        authorized_at=now,
        plan_sha256=plan.sha256,
        retained_sha256=plan.retained_sha256,
        phase_manifest=plan.phases,
    )
    audit = append_audit(
        session,
        context.identity.scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action=POSITIVE_ERASURE_ACTION,
        resource_type=POSITIVE_ERASURE_RESOURCE,
        resource_id=result.id,
        request_id=request_id,
        metadata=_metadata(result),
    )
    session.add(
        PositiveEvidenceErasure(
            **result.model_dump(exclude={"phase_manifest"}),
            phase_manifest=[phase.model_dump(mode="json") for phase in result.phase_manifest],
            audit_id=audit.id,
        )
    )
    session.flush()
    return result


def authorization_evidence(session: Session, tenant: UUID) -> dict[UUID, tuple[object, ...]]:
    stored = select(PositiveErasureChunk.step).where(PositiveErasureChunk.tenant_id == tenant)
    audited = select(AuditEvent.id).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == POSITIVE_CHUNK_ACTION,
            AuditEvent.resource_type == POSITIVE_CHUNK_RESOURCE,
        ),
    )
    if session.scalar(select(or_(stored.exists(), audited.exists()))):
        raise RecoveryBlocked("positive_evidence_erasure_progress_record_required")
    entries = session.scalars(_audit_query(tenant).limit(AUDIT_ENTRY_LIMIT + 1)).all()
    rows = session.scalars(
        select(PositiveEvidenceErasure)
        .where(PositiveEvidenceErasure.tenant_id == tenant)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    audit = {entry.resource_id: entry for entry in entries}
    if (
        len(audit) != len(entries)
        or len(rows) > AUDIT_ENTRY_LIMIT
        or audit.keys() != {row.id for row in rows}
    ):
        raise RecoveryBlocked(MISMATCH)
    bindings: dict[UUID, tuple[object, ...]] = {}
    for row in rows:
        entry = audit[row.id]
        try:
            verified = _verified_receipt(session, row, entry)
        except (ApiError, ValidationError):
            raise RecoveryBlocked(MISMATCH) from None
        bindings[row.id] = (row.id, verified.expiry_id, entry.id, entry.sequence, entry.entry_hash)
    return bindings
