"""Compare a restored database against a trusted retention recovery reference."""

import json
from collections.abc import Callable, Iterator, Set
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Row, Select, and_, or_, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import ZERO_HASH, verify_chain
from mediguard_api.db import MIGRATION_HEAD
from mediguard_api.investigations.models import InvestigationHoldRevision
from mediguard_api.retention.heartbeats import finalized_history
from mediguard_api.retention.models import (
    CredentialRetentionRun,
    HeartbeatRetentionRun,
    RetentionPolicyRevision,
    RetentionRun,
    SessionRetentionRun,
)
from mediguard_api.retention.recovery_record import (
    AUDIT_ENTRY_LIMIT,
    AUDIT_HASH_LENGTH,
    ERASURE_BATCH_LIMIT,
    FENCE_LIMIT,
    RECORD_AUDIT_LIMIT,
    TENANT_LIMIT,
    RecoveryBlocked,
    RecoveryRecord,
    TenantRecord,
)
from mediguard_api.saved_filters.models import (
    SavedFilter,
    SavedFilterExpiry,
    SavedFilterRetentionPolicy,
    SavedFilterRetentionRun,
)
from mediguard_api.sensors.models import SensorCredential, SensorHeartbeat
from mediguard_api.sources.models import SourceCompletion, SourceSession
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope


@dataclass(frozen=True)
class RecoveryCoverage:
    tenant_count: int
    fence_count: int
    session_receipt_count: int = 0
    credential_receipt_count: int = 0
    credential_erasure_count: int = 0
    heartbeat_receipt_count: int = 0
    heartbeat_erasure_count: int = 0
    saved_filter_receipt_count: int = 0
    saved_filter_erasure_count: int = 0


@dataclass(frozen=True)
class ErasureEvidence[ReceiptKey: (UUID, tuple[UUID, UUID])]:
    receipt_ids: frozenset[ReceiptKey]
    erasure_count: int
    digest: str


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
            if (
                session.scalar(select(InvestigationHoldRevision.operation_id).limit(1)) is not None
                or session.scalar(
                    select(AuditEvent.id)
                    .where(
                        (AuditEvent.action == "incident.retention_hold_changed")
                        | (AuditEvent.resource_type == "investigation_retention_hold")
                    )
                    .limit(1)
                )
                is not None
            ):
                raise RecoveryBlocked("investigation_hold_recovery_required")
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

    _verify_receipt_audit(
        session,
        tenant,
        approvers,
        kind="session",
        action="retention.sessions_removed",
        resource="session_retention_run",
    )
    return receipts


def _verify_receipt_audit(
    session: Session,
    tenant: UUID,
    approvers: dict[UUID, UUID],
    *,
    kind: Literal["session", "credential", "heartbeat"],
    action: str,
    resource: str,
) -> None:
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
        raise RecoveryBlocked(f"{kind}_retention_audit_mismatch")
    audited = {row.resource_id: row.user_actor_id for row in events}
    if audited.keys() - approvers.keys():
        raise RecoveryBlocked(f"missing_{kind}_retention_receipt")
    if len(events) != len(approvers) or audited != approvers:
        raise RecoveryBlocked(f"{kind}_retention_audit_mismatch")


def _credential_evidence(session: Session, tenant: UUID) -> ErasureEvidence[UUID]:
    rows = session.execute(
        select(CredentialRetentionRun, RetentionPolicyRevision)
        .outerjoin(
            RetentionPolicyRevision,
            (RetentionPolicyRevision.tenant_id == CredentialRetentionRun.tenant_id)
            & (RetentionPolicyRevision.version == CredentialRetentionRun.policy_version)
            & (
                RetentionPolicyRevision.revoked_credential_days
                == CredentialRetentionRun.retention_days
            ),
        )
        .where(CredentialRetentionRun.tenant_id == tenant)
        .order_by(CredentialRetentionRun.id)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    if len(rows) > AUDIT_ENTRY_LIMIT:
        raise RecoveryBlocked("credential_retention_receipt_limit")
    receipts: dict[UUID, tuple[object, ...]] = {}
    approvers: dict[UUID, UUID] = {}
    remaining: dict[UUID, int] = {}
    cutoffs: dict[UUID, datetime] = {}
    for receipt, policy in rows:
        if policy is None or policy.approved_at > receipt.executed_at:
            raise RecoveryBlocked("credential_retention_policy_mismatch")
        if not 0 <= receipt.proofs_erased <= ERASURE_BATCH_LIMIT:
            raise RecoveryBlocked("credential_retention_marker_mismatch")
        approvers[receipt.id] = receipt.approved_by
        remaining[receipt.id] = receipt.proofs_erased
        cutoffs[receipt.id] = receipt.cutoff_at
        receipts[receipt.id] = (
            receipt.id,
            receipt.policy_version,
            receipt.retention_days,
            receipt.approved_by,
            receipt.executed_at,
            receipt.cutoff_at,
            receipt.proofs_erased,
            policy.approved_by,
            policy.approved_at,
            policy.rationale,
            policy.completed_source_days,
            policy.expired_session_days,
        )
    _verify_receipt_audit(
        session,
        tenant,
        approvers,
        kind="credential",
        action="retention.credential_proofs_erased",
        resource="credential_retention_run",
    )

    statement = select(
        SensorCredential.id,
        SensorCredential.proof_erasure_run_id.label("erasure_run_id"),
        SensorCredential.sensor_id,
        SensorCredential.created_at,
        SensorCredential.created_by_user_id,
        SensorCredential.revoked_at.label("retention_time"),
        SensorCredential.revoked_by_user_id,
        SensorCredential.revocation_reason,
        (SensorCredential.token_hash.is_(None) & SensorCredential.key_id.is_(None)).label(
            "valid_marker"
        ),
    ).where(
        SensorCredential.tenant_id == tenant,
        SensorCredential.proof_erasure_run_id.is_not(None),
    )
    return _measure_erasure(
        session,
        statement,
        receipts,
        remaining,
        cutoffs,
        kind="credential",
        receipt_key=lambda row: row.erasure_run_id,
    )


def _heartbeat_evidence(session: Session, tenant: UUID) -> ErasureEvidence[UUID]:
    rows = session.execute(
        select(HeartbeatRetentionRun, RetentionPolicyRevision)
        .outerjoin(
            RetentionPolicyRevision,
            (RetentionPolicyRevision.tenant_id == HeartbeatRetentionRun.tenant_id)
            & (RetentionPolicyRevision.version == HeartbeatRetentionRun.policy_version)
            & (
                RetentionPolicyRevision.heartbeat_diagnostics_days
                == HeartbeatRetentionRun.retention_days
            ),
        )
        .where(HeartbeatRetentionRun.tenant_id == tenant)
        .order_by(HeartbeatRetentionRun.id)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    if len(rows) > AUDIT_ENTRY_LIMIT:
        raise RecoveryBlocked("heartbeat_retention_receipt_limit")
    receipts: dict[UUID, tuple[object, ...]] = {}
    approvers: dict[UUID, UUID] = {}
    remaining: dict[UUID, int] = {}
    cutoffs: dict[UUID, datetime] = {}
    for receipt, policy in rows:
        if policy is None or policy.approved_at > receipt.executed_at:
            raise RecoveryBlocked("heartbeat_retention_policy_mismatch")
        if not 0 <= receipt.diagnostics_erased <= ERASURE_BATCH_LIMIT:
            raise RecoveryBlocked("heartbeat_retention_marker_mismatch")
        approvers[receipt.id] = receipt.approved_by
        remaining[receipt.id] = receipt.diagnostics_erased
        cutoffs[receipt.id] = receipt.cutoff_at
        receipts[receipt.id] = (
            receipt.id,
            receipt.policy_version,
            receipt.retention_days,
            receipt.approved_by,
            receipt.executed_at,
            receipt.cutoff_at,
            receipt.diagnostics_erased,
            policy.approved_by,
            policy.approved_at,
            policy.rationale,
            policy.completed_source_days,
            policy.expired_session_days,
            policy.revoked_credential_days,
        )
    _verify_receipt_audit(
        session,
        tenant,
        approvers,
        kind="heartbeat",
        action="retention.heartbeat_diagnostics_erased",
        resource="heartbeat_retention_run",
    )
    beat = SensorHeartbeat
    statement = select(
        beat.id,
        beat.diagnostic_erasure_run_id.label("erasure_run_id"),
        beat.sensor_id,
        beat.credential_id,
        beat.heartbeat_id,
        beat.sequence,
        beat.request_hash,
        beat.received_at.label("retention_time"),
        beat.previous_received_at,
        and_(
            finalized_history(),
            beat.forwarder_version.is_(None),
            beat.zeek_version.is_(None),
            beat.reported_capture_state.is_(None),
            beat.capture_drops.is_(None),
            beat.pending_records.is_(None),
        ).label("valid_marker"),
    ).where(beat.tenant_id == tenant, beat.diagnostic_erasure_run_id.is_not(None))
    return _measure_erasure(
        session,
        statement,
        receipts,
        remaining,
        cutoffs,
        kind="heartbeat",
        receipt_key=lambda row: row.erasure_run_id,
    )


def _saved_filter_evidence(session: Session, tenant: UUID) -> ErasureEvidence[tuple[UUID, UUID]]:
    run, revision = SavedFilterRetentionRun, SavedFilterRetentionPolicy
    rows = session.execute(
        select(run, revision)
        .outerjoin(
            revision,
            and_(
                revision.tenant_id == run.tenant_id,
                revision.owner_id == run.owner_id,
                revision.version == run.policy_version,
                revision.retention_days == run.retention_days,
            ),
        )
        .where(run.tenant_id == tenant)
        .order_by(run.owner_id, run.id)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    if len(rows) > AUDIT_ENTRY_LIMIT:
        raise RecoveryBlocked("saved_filter_retention_receipt_limit")
    receipts: dict[tuple[UUID, UUID], tuple[object, ...]] = {}
    remaining: dict[tuple[UUID, UUID], int] = {}
    cutoffs: dict[tuple[UUID, UUID], datetime] = {}
    for receipt, policy in rows:
        executed_at = receipt.executed_at.astimezone(UTC)
        cutoff = receipt.cutoff_at.astimezone(UTC)
        if (
            policy is None
            or policy.approved_at.astimezone(UTC) > executed_at
            or not 1 <= receipt.retention_days <= 3650
            or cutoff != executed_at - timedelta(days=receipt.retention_days)
        ):
            raise RecoveryBlocked("saved_filter_retention_policy_mismatch")
        if not 0 <= receipt.filters_removed <= ERASURE_BATCH_LIMIT:
            raise RecoveryBlocked("saved_filter_retention_marker_mismatch")
        key = (receipt.owner_id, receipt.id)
        remaining[key] = receipt.filters_removed
        cutoffs[key] = receipt.cutoff_at
        receipts[key] = (
            receipt.owner_id,
            receipt.id,
            receipt.policy_version,
            receipt.retention_days,
            receipt.executed_at,
            receipt.cutoff_at,
            receipt.includes_events,
            receipt.filters_removed,
            policy.approved_at,
        )
    _verify_saved_filter_audit(session, tenant, receipts.keys())

    marker = SavedFilterExpiry
    still_present = (
        select(SavedFilter.id)
        .where(SavedFilter.tenant_id == tenant, SavedFilter.id == marker.filter_id)
        .exists()
    )
    statement = (
        select(
            marker.filter_id,
            marker.owner_id,
            marker.run_id,
            marker.resource,
            marker.deleted_version,
            marker.last_saved_at.label("retention_time"),
            and_(
                run.id.is_not(None),
                marker.resource.in_(("events", "alerts", "incidents")),
                marker.deleted_version.between(1, 2**31 - 1),
                or_(marker.resource != "events", run.includes_events),
                ~still_present,
            ).label("valid_marker"),
        )
        .outerjoin(
            run,
            and_(
                run.tenant_id == marker.tenant_id,
                run.owner_id == marker.owner_id,
                run.id == marker.run_id,
            ),
        )
        .where(marker.tenant_id == tenant)
        .order_by(marker.owner_id)
    )
    return _measure_erasure(
        session,
        statement,
        receipts,
        remaining,
        cutoffs,
        kind="saved_filter",
        receipt_key=lambda row: (row.owner_id, row.run_id),
    )


def _verify_saved_filter_audit(
    session: Session, tenant: UUID, receipts: Set[tuple[UUID, UUID]]
) -> None:
    action, resource = "saved_filter.retention_applied", "saved_filter_retention_run"
    events = session.execute(
        select(
            AuditEvent.user_actor_id,
            AuditEvent.resource_id,
            AuditEvent.action,
            AuditEvent.resource_type,
            AuditEvent.details["reason_code"].as_string(),
        )
        .where(
            AuditEvent.tenant_id == tenant,
            (AuditEvent.action == action) | (AuditEvent.resource_type == resource),
        )
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    audited: set[tuple[UUID, UUID]] = set()
    for owner, identifier, event_action, event_resource, reason in events:
        if (
            owner is None
            or event_action != action
            or event_resource != resource
            or reason != "retention_approved"
        ):
            raise RecoveryBlocked("saved_filter_retention_audit_mismatch")
        audited.add((owner, identifier))
    if audited - receipts:
        raise RecoveryBlocked("missing_saved_filter_retention_receipt")
    if len(events) != len(receipts) or audited != receipts:
        raise RecoveryBlocked("saved_filter_retention_audit_mismatch")


def _measure_erasure[ReceiptKey: (UUID, tuple[UUID, UUID])](
    session: Session,
    statement: Select[*tuple[Any, ...]],
    receipts: dict[ReceiptKey, tuple[object, ...]],
    remaining: dict[ReceiptKey, int],
    cutoffs: dict[ReceiptKey, datetime],
    *,
    kind: Literal["credential", "heartbeat", "saved_filter"],
    receipt_key: Callable[[Row[Any]], ReceiptKey],
) -> ErasureEvidence[ReceiptKey]:
    expected = sum(remaining.values())
    digest = sha256(bytes.fromhex(_binding_digest(receipts)))
    # Each marker query projects its retained row ID first.
    statement = statement.order_by(statement.selected_columns[0]).limit(expected + 1)
    statement = statement.execution_options(yield_per=256)
    with session.execute(statement) as markers:
        for row in markers:
            run_id = receipt_key(row)
            if (
                not remaining.get(run_id)
                or not row.valid_marker
                or row.retention_time is None
                or row.retention_time.astimezone(UTC) > cutoffs[run_id].astimezone(UTC)
            ):
                raise RecoveryBlocked(f"{kind}_retention_marker_mismatch")
            remaining[run_id] -= 1
            facts = [_binding_value(value) for value in tuple(row)[:-1]]
            digest.update(
                json.dumps(facts, ensure_ascii=True, separators=(",", ":")).encode("ascii")
            )
            digest.update(b"\n")
    if any(remaining.values()):
        raise RecoveryBlocked(f"{kind}_retention_marker_mismatch")
    return ErasureEvidence(frozenset(receipts), expected, digest.hexdigest())


def check_coverage(reference: Session, candidate: Session) -> RecoveryCoverage:
    """Compare two read-only restore snapshots while both runtimes are quiesced."""
    tenants = _tenant_ids(reference)
    if not tenants or _tenant_ids(candidate) != tenants:
        raise RecoveryBlocked("tenant_coverage_mismatch")
    fence_count = session_receipt_count = credential_receipt_count = credential_erasure_count = 0
    heartbeat_receipt_count = heartbeat_erasure_count = 0
    saved_filter_receipt_count = saved_filter_erasure_count = 0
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
        trusted = _credential_evidence(reference, tenant)
        restored = _credential_evidence(candidate, tenant)
        if trusted.receipt_ids - restored.receipt_ids:
            raise RecoveryBlocked("missing_credential_retention_receipt")
        if trusted != restored:
            raise RecoveryBlocked("credential_retention_receipt_mismatch")
        credential_receipt_count += len(restored.receipt_ids)
        credential_erasure_count += restored.erasure_count
        trusted = _heartbeat_evidence(reference, tenant)
        restored = _heartbeat_evidence(candidate, tenant)
        if trusted.receipt_ids - restored.receipt_ids:
            raise RecoveryBlocked("missing_heartbeat_retention_receipt")
        if trusted != restored:
            raise RecoveryBlocked("heartbeat_retention_receipt_mismatch")
        heartbeat_receipt_count += len(restored.receipt_ids)
        heartbeat_erasure_count += restored.erasure_count
        trusted_filters = _saved_filter_evidence(reference, tenant)
        restored_filters = _saved_filter_evidence(candidate, tenant)
        if trusted_filters.receipt_ids - restored_filters.receipt_ids:
            raise RecoveryBlocked("missing_saved_filter_retention_receipt")
        if trusted_filters != restored_filters:
            raise RecoveryBlocked("saved_filter_retention_receipt_mismatch")
        saved_filter_receipt_count += len(restored_filters.receipt_ids)
        saved_filter_erasure_count += restored_filters.erasure_count
    return RecoveryCoverage(
        len(tenants),
        fence_count,
        session_receipt_count,
        credential_receipt_count,
        credential_erasure_count,
        heartbeat_receipt_count,
        heartbeat_erasure_count,
        saved_filter_receipt_count,
        saved_filter_erasure_count,
    )


def _binding_value(value: object) -> str | int | None:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime) and value.utcoffset() is not None:
        return value.astimezone(UTC).isoformat(timespec="microseconds")
    if value is None or isinstance(value, (str, int)):
        return value
    raise RecoveryBlocked("retention_fence_mismatch")


def _binding_digest[Key: (UUID, tuple[UUID, UUID])](
    bindings: dict[Key, tuple[object, ...]],
) -> str:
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
        credential = _credential_evidence(reference, tenant)
        heartbeat = _heartbeat_evidence(reference, tenant)
        saved_filter = _saved_filter_evidence(reference, tenant)
        records.append(
            TenantRecord(
                tenant_id=tenant,
                audit_hashes="".join(hashes),
                fence_count=len(fences),
                binding_sha256=_binding_digest(fences),
                session_receipt_count=len(receipts),
                session_receipt_sha256=_binding_digest(receipts),
                credential_receipt_count=len(credential.receipt_ids),
                credential_erasure_count=credential.erasure_count,
                credential_sha256=credential.digest,
                heartbeat_receipt_count=len(heartbeat.receipt_ids),
                heartbeat_erasure_count=heartbeat.erasure_count,
                heartbeat_sha256=heartbeat.digest,
                saved_filter_receipt_count=len(saved_filter.receipt_ids),
                saved_filter_erasure_count=saved_filter.erasure_count,
                saved_filter_sha256=saved_filter.digest,
            )
        )
    return RecoveryRecord(version=5, tenants=tuple(records))


def check_record(record: RecoveryRecord, candidate: Session) -> RecoveryCoverage:
    tenants = _tenant_ids(candidate)
    if tenants != [entry.tenant_id for entry in record.tenants]:
        raise RecoveryBlocked("tenant_coverage_mismatch")
    fence_count = session_receipt_count = credential_receipt_count = credential_erasure_count = 0
    heartbeat_receipt_count = heartbeat_erasure_count = 0
    saved_filter_receipt_count = saved_filter_erasure_count = 0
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
        credential = _credential_evidence(candidate, entry.tenant_id)
        credential_receipt_count += _verify_erasure_record(
            credential,
            entry.credential_receipt_count,
            entry.credential_erasure_count,
            entry.credential_sha256,
            end == len(entry.audit_hashes),
            kind="credential",
        )
        credential_erasure_count += credential.erasure_count
        heartbeat = _heartbeat_evidence(candidate, entry.tenant_id)
        heartbeat_receipt_count += _verify_erasure_record(
            heartbeat,
            entry.heartbeat_receipt_count,
            entry.heartbeat_erasure_count,
            entry.heartbeat_sha256,
            end == len(entry.audit_hashes),
            kind="heartbeat",
        )
        heartbeat_erasure_count += heartbeat.erasure_count
        saved_filter = _saved_filter_evidence(candidate, entry.tenant_id)
        saved_filter_receipt_count += _verify_erasure_record(
            saved_filter,
            entry.saved_filter_receipt_count,
            entry.saved_filter_erasure_count,
            entry.saved_filter_sha256,
            end == len(entry.audit_hashes),
            kind="saved_filter",
        )
        saved_filter_erasure_count += saved_filter.erasure_count
    return RecoveryCoverage(
        len(tenants),
        fence_count,
        session_receipt_count,
        credential_receipt_count,
        credential_erasure_count,
        heartbeat_receipt_count,
        heartbeat_erasure_count,
        saved_filter_receipt_count,
        saved_filter_erasure_count,
    )


def _verify_erasure_record[Key: (UUID, tuple[UUID, UUID])](
    evidence: ErasureEvidence[Key],
    receipt_count: int | None,
    erasure_count: int | None,
    digest: str | None,
    exact_audit: bool,
    *,
    kind: Literal["credential", "heartbeat", "saved_filter"],
) -> int:
    found = len(evidence.receipt_ids)
    if receipt_count is None:
        # Older formats cannot establish erasure coverage in an unseen audit suffix.
        if found or not exact_audit:
            raise RecoveryBlocked(f"{kind}_retention_record_required")
    elif found < receipt_count:
        raise RecoveryBlocked(f"missing_{kind}_retention_receipt")
    elif (
        found != receipt_count
        or evidence.erasure_count != erasure_count
        or evidence.digest != digest
    ):
        raise RecoveryBlocked(f"{kind}_retention_receipt_mismatch")
    return found
