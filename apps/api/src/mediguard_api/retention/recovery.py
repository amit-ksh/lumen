"""Compare a restored database against a trusted retention recovery reference."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import ZERO_HASH, verify_chain
from mediguard_api.db import MIGRATION_HEAD
from mediguard_api.retention.models import (
    CredentialRetentionRun,
    RetentionPolicyRevision,
    RetentionRun,
    SessionRetentionRun,
)
from mediguard_api.retention.recovery_record import (
    AUDIT_ENTRY_LIMIT,
    AUDIT_HASH_LENGTH,
    FENCE_LIMIT,
    RECORD_AUDIT_LIMIT,
    TENANT_LIMIT,
    RecoveryBlocked,
    RecoveryRecord,
    TenantRecord,
)
from mediguard_api.sources.models import SourceCompletion, SourceSession
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope


@dataclass(frozen=True)
class RecoveryCoverage:
    tenant_count: int
    fence_count: int
    session_receipt_count: int = 0


@contextmanager
def snapshot(engine: Engine) -> Iterator[Session]:
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
        with connection.begin(), Session(bind=connection) as session:
            session.execute(text("SET TRANSACTION READ ONLY"))
            session.execute(text("SET LOCAL statement_timeout = '5s'"))
            session.execute(text("SET LOCAL lock_timeout = '1s'"))
            revisions = session.scalars(
                text("SELECT version_num FROM alembic_version LIMIT 2")
            ).all()
            if revisions != [MIGRATION_HEAD]:
                raise RecoveryBlocked("migration_required")
            # A receipt class must have a recovery binding before the verifier can accept it.
            if session.scalar(select(CredentialRetentionRun.id).limit(1)) is not None:
                raise RecoveryBlocked("credential_retention_recovery_required")
            yield session


def _tenant_ids(session: Session) -> list[UUID]:
    tenants = list(session.scalars(select(Tenant.id).order_by(Tenant.id).limit(TENANT_LIMIT + 1)))
    if len(tenants) > TENANT_LIMIT:
        raise RecoveryBlocked("tenant_limit")
    return tenants


def _head(session: Session, tenant: UUID) -> AuditHead:
    if not verify_chain(
        session, TenantScope(tenant), read_only_snapshot=True, max_entries=AUDIT_ENTRY_LIMIT
    ).valid:
        raise RecoveryBlocked("audit_verification_failed")
    head = session.get(AuditHead, tenant)
    assert head is not None
    return head


def _check_prefix(reference: Session, current: AuditHead, restored: AuditHead) -> None:
    prefix_hash: str | None
    if restored.last_sequence > current.last_sequence:
        raise RecoveryBlocked("audit_lineage_mismatch")
    if restored.last_sequence == current.last_sequence:
        prefix_hash = current.last_hash
    elif restored.last_sequence == 0:
        prefix_hash = ZERO_HASH
    else:
        prefix_hash = reference.scalar(
            select(AuditEvent.entry_hash).where(
                AuditEvent.tenant_id == restored.tenant_id,
                AuditEvent.sequence == restored.last_sequence,
            )
        )
    if prefix_hash != restored.last_hash:
        raise RecoveryBlocked("audit_lineage_mismatch")


def _fences(session: Session, tenant: UUID) -> dict[UUID, tuple[object, ...]]:
    rows = session.execute(
        select(
            RetentionRun.id,
            RetentionRun.source_session_id,
            RetentionRun.completion_id,
            SourceSession.sensor_id,
            SourceSession.fixture_id,
            SourceSession.simulation_run_id,
            SourceSession.manifest_sha256,
            SourceSession.content_sha256,
            SourceSession.capture_segment_id,
            SourceCompletion.facts_sha256,
            RetentionRun.policy_version,
            RetentionRun.retention_days,
            RetentionRun.approved_by,
            RetentionRun.source_ready_at,
            RetentionRun.eligible_after,
            RetentionRun.fenced_at,
        )
        .select_from(RetentionRun)
        .outerjoin(
            SourceSession,
            (SourceSession.tenant_id == RetentionRun.tenant_id)
            & (SourceSession.id == RetentionRun.source_session_id),
        )
        .outerjoin(
            SourceCompletion,
            (SourceCompletion.tenant_id == RetentionRun.tenant_id)
            & (SourceCompletion.source_session_id == RetentionRun.source_session_id)
            & (SourceCompletion.id == RetentionRun.completion_id),
        )
        .where(RetentionRun.tenant_id == tenant)
        .order_by(RetentionRun.id)
        .limit(FENCE_LIMIT + 1)
    ).all()
    if len(rows) > FENCE_LIMIT:
        raise RecoveryBlocked("fence_limit")
    if any(row.sensor_id is None or row.facts_sha256 is None for row in rows):
        raise RecoveryBlocked("retention_fence_mismatch")
    starts = session.execute(
        select(AuditEvent.resource_id, AuditEvent.user_actor_id)
        .where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.action == "retention.started",
            AuditEvent.resource_type == "retention_run",
            AuditEvent.actor_type == "user",
        )
        .limit(FENCE_LIMIT + 1)
    ).all()
    fences = {row.id: tuple(row) for row in rows}
    if len(starts) != len(fences) or {run_id: actor for run_id, actor in starts} != {
        row.id: row.approved_by for row in rows
    }:
        raise RecoveryBlocked("approval_coverage_mismatch")
    return fences


def _session_receipts(session: Session, tenant: UUID) -> dict[UUID, tuple[object, ...]]:
    rows = session.execute(
        select(SessionRetentionRun, RetentionPolicyRevision)
        .outerjoin(
            RetentionPolicyRevision,
            (RetentionPolicyRevision.tenant_id == SessionRetentionRun.tenant_id)
            & (RetentionPolicyRevision.version == SessionRetentionRun.policy_version)
            & (RetentionPolicyRevision.expired_session_days == SessionRetentionRun.retention_days),
        )
        .where(SessionRetentionRun.tenant_id == tenant)
        .order_by(SessionRetentionRun.id)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    if len(rows) > AUDIT_ENTRY_LIMIT:
        raise RecoveryBlocked("session_retention_receipt_limit")
    receipts: dict[UUID, tuple[object, ...]] = {}
    approvers: dict[UUID, UUID] = {}
    for receipt, policy in rows:
        if policy is None or policy.approved_at > receipt.executed_at:
            raise RecoveryBlocked("session_retention_policy_mismatch")
        approvers[receipt.id] = receipt.approved_by
        receipts[receipt.id] = (
            receipt.id,
            receipt.policy_version,
            receipt.retention_days,
            receipt.approved_by,
            receipt.executed_at,
            receipt.cutoff_at,
            receipt.sessions_removed,
            policy.approved_by,
            policy.approved_at,
            policy.rationale,
            policy.completed_source_days,
        )

    action, resource = "retention.sessions_removed", "session_retention_run"
    events = session.execute(
        select(
            AuditEvent.resource_id,
            AuditEvent.user_actor_id,
            AuditEvent.action,
            AuditEvent.resource_type,
        )
        .where(
            AuditEvent.tenant_id == tenant,
            (AuditEvent.action == action) | (AuditEvent.resource_type == resource),
        )
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    if any(row.action != action or row.resource_type != resource for row in events):
        raise RecoveryBlocked("session_retention_audit_mismatch")
    audited = {row.resource_id: row.user_actor_id for row in events}
    if audited.keys() - receipts.keys():
        raise RecoveryBlocked("missing_session_retention_receipt")
    if len(events) != len(receipts) or audited != approvers:
        raise RecoveryBlocked("session_retention_audit_mismatch")
    return receipts


def check_coverage(reference: Session, candidate: Session) -> RecoveryCoverage:
    """Compare two read-only restore snapshots while both runtimes are quiesced."""
    tenants = _tenant_ids(reference)
    if not tenants or _tenant_ids(candidate) != tenants:
        raise RecoveryBlocked("tenant_coverage_mismatch")
    fence_count = session_receipt_count = 0
    for tenant in tenants:
        current = _head(reference, tenant)
        prior = _head(candidate, tenant)
        _check_prefix(reference, current, prior)
        expected, found = _fences(reference, tenant), _fences(candidate, tenant)
        if expected.keys() - found.keys():
            raise RecoveryBlocked("missing_retention_fence")
        if expected != found:
            raise RecoveryBlocked("retention_fence_mismatch")
        fence_count += len(found)
        expected_receipts = _session_receipts(reference, tenant)
        found_receipts = _session_receipts(candidate, tenant)
        if expected_receipts.keys() - found_receipts.keys():
            raise RecoveryBlocked("missing_session_retention_receipt")
        if expected_receipts != found_receipts:
            raise RecoveryBlocked("session_retention_receipt_mismatch")
        session_receipt_count += len(found_receipts)
    return RecoveryCoverage(len(tenants), fence_count, session_receipt_count)


def _binding_value(value: object) -> str | int | None:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime) and value.utcoffset() is not None:
        return value.astimezone(UTC).isoformat(timespec="microseconds")
    if value is None or isinstance(value, (str, int)):
        return value
    raise RecoveryBlocked("retention_fence_mismatch")


def _binding_digest(bindings: dict[UUID, tuple[object, ...]]) -> str:
    facts = [
        [_binding_value(value) for value in bindings[identifier]] for identifier in sorted(bindings)
    ]
    encoded = json.dumps(facts, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return sha256(encoded).hexdigest()


def capture_record(reference: Session) -> RecoveryRecord:
    tenants = _tenant_ids(reference)
    if not tenants:
        raise RecoveryBlocked("tenant_coverage_mismatch")
    total_entries = 0
    records: list[TenantRecord] = []
    for tenant in tenants:
        head = _head(reference, tenant)
        total_entries += head.last_sequence
        if total_entries > RECORD_AUDIT_LIMIT:
            raise RecoveryBlocked("recovery_record_limit")
        hashes = reference.scalars(
            select(AuditEvent.entry_hash)
            .where(AuditEvent.tenant_id == tenant)
            .order_by(AuditEvent.sequence)
            .limit(AUDIT_ENTRY_LIMIT + 1)
        ).all()
        assert len(hashes) == head.last_sequence
        fences = _fences(reference, tenant)
        receipts = _session_receipts(reference, tenant)
        records.append(
            TenantRecord(
                tenant_id=tenant,
                audit_hashes="".join(hashes),
                fence_count=len(fences),
                binding_sha256=_binding_digest(fences),
                session_receipt_count=len(receipts),
                session_receipt_sha256=_binding_digest(receipts),
            )
        )
    return RecoveryRecord(version=2, tenants=tuple(records))


def check_record(record: RecoveryRecord, candidate: Session) -> RecoveryCoverage:
    tenants = _tenant_ids(candidate)
    if tenants != [entry.tenant_id for entry in record.tenants]:
        raise RecoveryBlocked("tenant_coverage_mismatch")
    fence_count = session_receipt_count = 0
    for entry in record.tenants:
        head = _head(candidate, entry.tenant_id)
        end = head.last_sequence * AUDIT_HASH_LENGTH
        if end > len(entry.audit_hashes):
            raise RecoveryBlocked("audit_lineage_mismatch")
        expected_hash = entry.audit_hashes[end - AUDIT_HASH_LENGTH : end] if end else ZERO_HASH
        if expected_hash != head.last_hash:
            raise RecoveryBlocked("audit_lineage_mismatch")
        fences = _fences(candidate, entry.tenant_id)
        if len(fences) < entry.fence_count:
            raise RecoveryBlocked("missing_retention_fence")
        if len(fences) != entry.fence_count or _binding_digest(fences) != entry.binding_sha256:
            raise RecoveryBlocked("retention_fence_mismatch")
        fence_count += len(fences)
        receipts = _session_receipts(candidate, entry.tenant_id)
        if entry.session_receipt_count is None:
            # A legacy record cannot prove receipt absence in its unseen audit suffix.
            if receipts or end != len(entry.audit_hashes):
                raise RecoveryBlocked("session_retention_record_required")
        else:
            if len(receipts) < entry.session_receipt_count:
                raise RecoveryBlocked("missing_session_retention_receipt")
            if (
                len(receipts) != entry.session_receipt_count
                or _binding_digest(receipts) != entry.session_receipt_sha256
            ):
                raise RecoveryBlocked("session_retention_receipt_mismatch")
        session_receipt_count += len(receipts)
    return RecoveryCoverage(len(tenants), fence_count, session_receipt_count)
