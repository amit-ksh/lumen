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

from mediguard_api.audit import epoch_receipts
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import (
    POSITIVE_EXPIRY_ACTION,
    POSITIVE_EXPIRY_RESOURCE,
    ZERO_HASH,
    verify_chain,
)
from mediguard_api.db import MIGRATION_HEAD
from mediguard_api.investigations.models import (
    InvestigationHandle,
    InvestigationHistory,
    InvestigationHoldRevision,
)
from mediguard_api.retention import (
    configuration_recovery,
    identity_recovery,
    positive_erasure,
    positive_erasure_recovery,
)
from mediguard_api.retention.heartbeats import finalized_history
from mediguard_api.retention.investigation_recovery import retirement_evidence
from mediguard_api.retention.models import (
    CredentialRetentionRun,
    HeartbeatRetentionRun,
    PositiveEvidenceExpiry,
    RetentionPolicyRevision,
    RetentionRun,
    SessionRetentionRun,
)
from mediguard_api.retention.positive_expiry_recovery import (
    LEGACY as POSITIVE_EXPIRY_LEGACY,
)
from mediguard_api.retention.positive_expiry_recovery import (
    MISMATCH as POSITIVE_EXPIRY_MISMATCH,
)
from mediguard_api.retention.positive_expiry_recovery import (
    MISSING as MISSING_POSITIVE_EXPIRY,
)
from mediguard_api.retention.positive_expiry_recovery import (
    expiry_evidence,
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
    investigation_hold_count: int = 0
    active_investigation_hold_count: int = 0
    investigation_retirement_count: int = 0
    positive_expiry_count: int = 0
    positive_erasure_count: int = 0
    positive_progress_count: int = 0
    configuration_approval_count: int = 0
    configuration_erasure_count: int = 0
    identity_approval_count: int = 0
    device_erasure_count: int = 0
    audit_epoch_seal_count: int = 0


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
            yield session


def _tenant_ids(session: Session) -> list[UUID]:
    tenants = list(session.scalars(select(Tenant.id).order_by(Tenant.id).limit(TENANT_LIMIT + 1)))
    if len(tenants) > TENANT_LIMIT:
        raise RecoveryBlocked("tenant_limit")
    return tenants


def _require_supported_expiry(session: Session, tenant: UUID) -> None:
    approval = select(PositiveEvidenceExpiry.id).where(PositiveEvidenceExpiry.tenant_id == tenant)
    audit = select(AuditEvent.id).where(
        AuditEvent.tenant_id == tenant,
        or_(
            AuditEvent.action == POSITIVE_EXPIRY_ACTION,
            AuditEvent.resource_type == POSITIVE_EXPIRY_RESOURCE,
        ),
    )
    if session.scalar(select(or_(approval.exists(), audit.exists()))):
        raise RecoveryBlocked(POSITIVE_EXPIRY_LEGACY)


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


def _hold_audit(session: Session, tenant: UUID) -> dict[UUID, tuple[UUID, int]]:
    action, resource = "incident.retention_hold_changed", "investigation_retention_hold"
    events = session.execute(
        select(
            AuditEvent.resource_id,
            AuditEvent.user_actor_id,
            AuditEvent.actor_type,
            AuditEvent.action,
            AuditEvent.resource_type,
            AuditEvent.details,
            AuditEvent.sequence,
        )
        .where(
            AuditEvent.tenant_id == tenant,
            (AuditEvent.action == action) | (AuditEvent.resource_type == resource),
        )
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    audited: dict[UUID, tuple[UUID, int]] = {}
    for operation, actor, actor_type, event_action, event_resource, details, sequence in events:
        if (
            actor is None
            or actor_type != "user"
            or event_action != action
            or event_resource != resource
            or details
            != {
                "outcome": "success",
                "fields_changed": ["held", "version"],
                "reason_code": "user_requested",
            }
            or operation in audited
        ):
            raise RecoveryBlocked("investigation_hold_audit_mismatch")
        audited[operation] = (actor, sequence)
    return audited


def _hold_evidence(session: Session, tenant: UUID) -> tuple[dict[UUID, tuple[object, ...]], int]:
    hold, handle, history = InvestigationHoldRevision, InvestigationHandle, InvestigationHistory
    rows = session.execute(
        select(
            hold,
            handle.initial_state["version"].label("anchor_version"),
            handle.registered_at,
            history.audit_id,
            history.created_at,
        )
        .outerjoin(
            handle,
            and_(
                handle.tenant_id == hold.tenant_id,
                handle.kind == hold.kind,
                handle.id == hold.incident_id,
            ),
        )
        .outerjoin(
            history,
            and_(
                history.tenant_id == hold.tenant_id,
                history.kind == hold.kind,
                history.incident_id == hold.incident_id,
                history.version == hold.investigation_version,
            ),
        )
        .where(hold.tenant_id == tenant)
        .order_by(hold.kind, hold.incident_id, hold.version)
        .limit(AUDIT_ENTRY_LIMIT + 1)
    ).all()
    if len(rows) > AUDIT_ENTRY_LIMIT:
        raise RecoveryBlocked("investigation_hold_revision_limit")
    audited = _hold_audit(session, tenant)
    bindings: dict[UUID, tuple[object, ...]] = {}
    heads: dict[tuple[str, UUID], tuple[InvestigationHoldRevision, int]] = {}
    for row, anchor_version, registered_at, audit_id, created_at in rows:
        changed_at = row.changed_at.astimezone(UTC)
        reviewed_at = created_at.astimezone(UTC) if created_at is not None else None
        if (
            type(anchor_version) is not int
            or not 1 <= anchor_version <= row.investigation_version
            or registered_at is None
            or (reviewed_at is not None and changed_at < reviewed_at)
            or (
                reviewed_at is None
                and (row.kind == "manual" or row.investigation_version != anchor_version)
            )
            or (
                reviewed_at is not None
                and row.kind != "manual"
                and row.investigation_version == anchor_version
            )
        ):
            raise RecoveryBlocked("investigation_hold_case_mismatch")
        event = audited.pop(row.operation_id, None)
        if event is None or event[0] != row.actor_id:
            raise RecoveryBlocked("investigation_hold_audit_mismatch")
        sequence = event[1]
        key = (row.kind, row.incident_id)
        if key in heads:
            prior, prior_sequence = heads[key]
            valid = (
                row.version == prior.version + 1
                and row.held != prior.held
                and row.investigation_version >= prior.investigation_version
                and changed_at >= prior.changed_at.astimezone(UTC)
                and sequence > prior_sequence
            )
        else:
            valid = row.version == 1 and row.held
        if not valid:
            raise RecoveryBlocked("investigation_hold_history_mismatch")
        heads[key] = (row, sequence)
        bindings[row.operation_id] = (
            tenant,
            row.kind,
            row.incident_id,
            row.version,
            row.investigation_version,
            row.actor_id,
            row.operation_id,
            row.held,
            changed_at,
            sequence,
            anchor_version,
            registered_at.astimezone(UTC),
            audit_id,
            reviewed_at,
        )
    if audited:
        raise RecoveryBlocked("missing_investigation_hold_revision")
    return bindings, sum(row.held for row, _ in heads.values())


def check_coverage(reference: Session, candidate: Session) -> RecoveryCoverage:
    """Compare two read-only restore snapshots while both runtimes are quiesced."""
    tenants = _tenant_ids(reference)
    if not tenants or _tenant_ids(candidate) != tenants:
        raise RecoveryBlocked("tenant_coverage_mismatch")
    fence_count = session_receipt_count = credential_receipt_count = credential_erasure_count = 0
    heartbeat_receipt_count = heartbeat_erasure_count = 0
    saved_filter_receipt_count = saved_filter_erasure_count = 0
    investigation_hold_count = active_investigation_hold_count = investigation_retirement_count = 0
    positive_expiry_count = positive_erasure_count = positive_progress_count = 0
    configuration_approval_count = 0
    configuration_erasure_count = 0
    identity_approval_count = 0
    device_erasure_count = 0
    audit_epoch_seal_count = 0
    for tenant in tenants:
        current = _head(reference, tenant)
        prior = _head(candidate, tenant)
        _check_prefix(reference, current, prior)
        expected_seals = epoch_receipts.seal_evidence(reference, tenant, current)
        found_seals = epoch_receipts.seal_evidence(candidate, tenant, prior)
        if expected_seals.keys() - found_seals.keys():
            raise RecoveryBlocked("missing_audit_epoch_seal")
        if expected_seals != found_seals:
            raise RecoveryBlocked("audit_epoch_seal_mismatch")
        audit_epoch_seal_count += len(found_seals)
        expected_identity = identity_recovery.evidence(reference, tenant)
        found_identity = identity_recovery.evidence(candidate, tenant)
        if expected_identity.device_erasures.keys() - found_identity.device_erasures.keys():
            raise RecoveryBlocked(identity_recovery.ERASURE_MISSING)
        if expected_identity.device_erasures != found_identity.device_erasures:
            raise RecoveryBlocked(identity_recovery.ERASURE_MISMATCH)
        device_erasure_count += len(found_identity.device_erasures)
        if expected_identity.approvals.keys() - found_identity.approvals.keys():
            raise RecoveryBlocked(identity_recovery.MISSING)
        if expected_identity.approvals != found_identity.approvals:
            raise RecoveryBlocked(identity_recovery.MISMATCH)
        identity_approval_count += len(found_identity.approvals)
        expected_configuration = configuration_recovery.evidence(reference, tenant)
        found_configuration = configuration_recovery.evidence(candidate, tenant)
        if expected_configuration.erasures.keys() - found_configuration.erasures.keys():
            raise RecoveryBlocked(configuration_recovery.ERASURE_MISSING)
        if expected_configuration.erasures != found_configuration.erasures:
            raise RecoveryBlocked(configuration_recovery.ERASURE_MISMATCH)
        configuration_erasure_count += len(found_configuration.erasures)
        if expected_configuration.approvals.keys() - found_configuration.approvals.keys():
            raise RecoveryBlocked(configuration_recovery.MISSING)
        if expected_configuration.approvals != found_configuration.approvals:
            raise RecoveryBlocked(configuration_recovery.MISMATCH)
        configuration_approval_count += len(found_configuration.approvals)
        trusted_removal = positive_erasure_recovery.erasure_evidence(reference, tenant)
        restored_removal = positive_erasure_recovery.erasure_evidence(candidate, tenant)
        if trusted_removal.authorizations.keys() - restored_removal.authorizations.keys():
            raise RecoveryBlocked(positive_erasure.MISSING)
        if trusted_removal.authorizations != restored_removal.authorizations:
            raise RecoveryBlocked(positive_erasure.MISMATCH)
        if trusted_removal.progress != restored_removal.progress:
            raise RecoveryBlocked(positive_erasure_recovery.MISMATCH)
        positive_erasure_count += len(restored_removal.authorizations)
        positive_progress_count += len(restored_removal.progress)
        trusted_expiry = expiry_evidence(
            reference, tenant, verified_retained_digests=trusted_removal.retained_expiry_digests
        )
        restored_expiry = expiry_evidence(
            candidate, tenant, verified_retained_digests=restored_removal.retained_expiry_digests
        )
        if trusted_expiry.keys() - restored_expiry.keys():
            raise RecoveryBlocked(MISSING_POSITIVE_EXPIRY)
        if trusted_expiry != restored_expiry:
            raise RecoveryBlocked(POSITIVE_EXPIRY_MISMATCH)
        positive_expiry_count += len(restored_expiry)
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
        expected_holds, _ = _hold_evidence(reference, tenant)
        found_holds, active = _hold_evidence(candidate, tenant)
        if expected_holds.keys() - found_holds.keys():
            raise RecoveryBlocked("missing_investigation_hold_revision")
        if expected_holds != found_holds:
            raise RecoveryBlocked("investigation_hold_revision_mismatch")
        investigation_hold_count += len(found_holds)
        active_investigation_hold_count += active
        expected_retirements = retirement_evidence(
            reference, tenant, verified_detectors=trusted_removal.detectors
        )
        restored_retirements = retirement_evidence(
            candidate, tenant, verified_detectors=restored_removal.detectors
        )
        if expected_retirements.keys() - restored_retirements.keys():
            raise RecoveryBlocked("missing_investigation_retirement_receipt")
        if expected_retirements != restored_retirements:
            raise RecoveryBlocked("investigation_retirement_receipt_mismatch")
        investigation_retirement_count += len(restored_retirements)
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
        investigation_hold_count,
        active_investigation_hold_count,
        investigation_retirement_count,
        positive_expiry_count,
        positive_erasure_count,
        positive_progress_count,
        configuration_approval_count,
        configuration_erasure_count,
        identity_approval_count,
        device_erasure_count,
        audit_epoch_seal_count,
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


def _seal_digest(seals: dict[UUID, str]) -> str:
    return _binding_digest(
        {identifier: (identifier, digest) for identifier, digest in seals.items()}
    )


def capture_record(reference: Session) -> RecoveryRecord:
    tenants = _tenant_ids(reference)
    if not tenants:
        raise RecoveryBlocked("tenant_coverage_mismatch")
    total_entries = 0
    records: list[TenantRecord] = []
    for tenant in tenants:
        head = _head(reference, tenant)
        seals = epoch_receipts.seal_evidence(reference, tenant, head)
        configuration = configuration_recovery.evidence(reference, tenant)
        identity = identity_recovery.evidence(reference, tenant)
        positive_removal = positive_erasure_recovery.erasure_evidence(reference, tenant)
        positive_expiry = expiry_evidence(
            reference, tenant, verified_retained_digests=positive_removal.retained_expiry_digests
        )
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
        holds, _ = _hold_evidence(reference, tenant)
        retirements = retirement_evidence(
            reference, tenant, verified_detectors=positive_removal.detectors
        )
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
                investigation_hold_count=len(holds),
                investigation_hold_sha256=_binding_digest(holds),
                investigation_retirement_count=len(retirements),
                investigation_retirement_sha256=_binding_digest(retirements),
                positive_expiry_count=len(positive_expiry),
                positive_expiry_sha256=_binding_digest(positive_expiry),
                positive_erasure_count=len(positive_removal.authorizations),
                positive_erasure_sha256=_binding_digest(positive_removal.authorizations),
                positive_progress_count=len(positive_removal.progress),
                positive_progress_sha256=_binding_digest(positive_removal.progress),
                configuration_approval_count=len(configuration.approvals),
                configuration_approval_sha256=_binding_digest(configuration.approvals),
                configuration_erasure_count=len(configuration.erasures),
                configuration_erasure_sha256=_binding_digest(configuration.erasures),
                identity_approval_count=len(identity.approvals),
                identity_approval_sha256=_binding_digest(identity.approvals),
                device_erasure_count=len(identity.device_erasures),
                device_erasure_sha256=_binding_digest(identity.device_erasures),
                audit_epoch_seal_count=len(seals),
                audit_epoch_seal_sha256=_seal_digest(seals),
            )
        )
    if any(entry.audit_epoch_seal_count for entry in records):
        return RecoveryRecord(version=16, tenants=tuple(records))
    records = [
        entry.model_copy(update={"audit_epoch_seal_count": None, "audit_epoch_seal_sha256": None})
        for entry in records
    ]
    if any(entry.device_erasure_count for entry in records):
        return RecoveryRecord(version=15, tenants=tuple(records))
    records = [
        entry.model_copy(update={"device_erasure_count": None, "device_erasure_sha256": None})
        for entry in records
    ]
    if any(entry.identity_approval_count for entry in records):
        return RecoveryRecord(version=14, tenants=tuple(records))
    records = [
        entry.model_copy(update={"identity_approval_count": None, "identity_approval_sha256": None})
        for entry in records
    ]
    if any(entry.configuration_erasure_count for entry in records):
        return RecoveryRecord(version=13, tenants=tuple(records))
    records = [
        entry.model_copy(
            update={"configuration_erasure_count": None, "configuration_erasure_sha256": None}
        )
        for entry in records
    ]
    if any(entry.configuration_approval_count for entry in records):
        return RecoveryRecord(version=12, tenants=tuple(records))
    records = [
        entry.model_copy(
            update={
                "configuration_approval_count": None,
                "configuration_approval_sha256": None,
            }
        )
        for entry in records
    ]
    if any(entry.positive_progress_count for entry in records):
        return RecoveryRecord(version=11, tenants=tuple(records))
    records = [
        entry.model_copy(update={"positive_progress_count": None, "positive_progress_sha256": None})
        for entry in records
    ]
    if any(entry.positive_erasure_count for entry in records):
        return RecoveryRecord(version=10, tenants=tuple(records))
    return RecoveryRecord(
        version=9,
        tenants=tuple(
            entry.model_copy(
                update={"positive_erasure_count": None, "positive_erasure_sha256": None}
            )
            for entry in records
        ),
    )


def check_record(record: RecoveryRecord, candidate: Session) -> RecoveryCoverage:
    tenants = _tenant_ids(candidate)
    if tenants != [entry.tenant_id for entry in record.tenants]:
        raise RecoveryBlocked("tenant_coverage_mismatch")
    fence_count = session_receipt_count = credential_receipt_count = credential_erasure_count = 0
    heartbeat_receipt_count = heartbeat_erasure_count = 0
    saved_filter_receipt_count = saved_filter_erasure_count = 0
    investigation_hold_count = active_investigation_hold_count = investigation_retirement_count = 0
    positive_expiry_count = positive_erasure_count = positive_progress_count = 0
    configuration_approval_count = 0
    configuration_erasure_count = 0
    identity_approval_count = 0
    device_erasure_count = 0
    audit_epoch_seal_count = 0
    for entry in record.tenants:
        if entry.audit_epoch_seal_count is None:
            epoch_receipts.require_unsealed(candidate, entry.tenant_id)
        if entry.identity_approval_count is None:
            identity_recovery.require_covered(candidate, entry.tenant_id)
        if entry.configuration_approval_count is None:
            configuration_recovery.require_covered(candidate, entry.tenant_id)
        head = _head(candidate, entry.tenant_id)
        end = head.last_sequence * AUDIT_HASH_LENGTH
        if end > len(entry.audit_hashes):
            raise RecoveryBlocked("audit_lineage_mismatch")
        expected_hash = entry.audit_hashes[end - AUDIT_HASH_LENGTH : end] if end else ZERO_HASH
        if expected_hash != head.last_hash:
            raise RecoveryBlocked("audit_lineage_mismatch")
        if entry.audit_epoch_seal_count is not None:
            seals = epoch_receipts.seal_evidence(candidate, entry.tenant_id, head)
            if len(seals) < entry.audit_epoch_seal_count:
                raise RecoveryBlocked("missing_audit_epoch_seal")
            if (
                len(seals) != entry.audit_epoch_seal_count
                or _seal_digest(seals) != entry.audit_epoch_seal_sha256
            ):
                raise RecoveryBlocked("audit_epoch_seal_mismatch")
            audit_epoch_seal_count += len(seals)
        if entry.identity_approval_count is not None:
            identity = identity_recovery.evidence(
                candidate,
                entry.tenant_id,
                cover_device_erasure=entry.device_erasure_count is not None,
            )
            if entry.device_erasure_count is not None:
                erased = len(identity.device_erasures)
                if erased < entry.device_erasure_count:
                    raise RecoveryBlocked(identity_recovery.ERASURE_MISSING)
                if (
                    erased != entry.device_erasure_count
                    or _binding_digest(identity.device_erasures) != entry.device_erasure_sha256
                ):
                    raise RecoveryBlocked(identity_recovery.ERASURE_MISMATCH)
                device_erasure_count += erased
            approved = len(identity.approvals)
            if approved < entry.identity_approval_count:
                raise RecoveryBlocked(identity_recovery.MISSING)
            if (
                approved != entry.identity_approval_count
                or _binding_digest(identity.approvals) != entry.identity_approval_sha256
            ):
                raise RecoveryBlocked(identity_recovery.MISMATCH)
            identity_approval_count += approved
        if entry.configuration_approval_count is not None:
            configuration = configuration_recovery.evidence(
                candidate,
                entry.tenant_id,
                cover_erasure=entry.configuration_erasure_count is not None,
            )
            erased = len(configuration.erasures)
            if entry.configuration_erasure_count is not None:
                if erased < entry.configuration_erasure_count:
                    raise RecoveryBlocked(configuration_recovery.ERASURE_MISSING)
                if (
                    erased != entry.configuration_erasure_count
                    or _binding_digest(configuration.erasures) != entry.configuration_erasure_sha256
                ):
                    raise RecoveryBlocked(configuration_recovery.ERASURE_MISMATCH)
            configuration_erasure_count += erased
            approved = len(configuration.approvals)
            if approved < entry.configuration_approval_count:
                raise RecoveryBlocked(configuration_recovery.MISSING)
            if (
                approved != entry.configuration_approval_count
                or _binding_digest(configuration.approvals) != entry.configuration_approval_sha256
            ):
                raise RecoveryBlocked(configuration_recovery.MISMATCH)
            configuration_approval_count += approved
        removal = positive_erasure_recovery.erasure_evidence(candidate, entry.tenant_id)
        if entry.positive_erasure_count is None:
            if removal.authorizations:
                raise RecoveryBlocked(positive_erasure.LEGACY)
        elif len(removal.authorizations) < entry.positive_erasure_count:
            raise RecoveryBlocked(positive_erasure.MISSING)
        elif (
            len(removal.authorizations) != entry.positive_erasure_count
            or _binding_digest(removal.authorizations) != entry.positive_erasure_sha256
        ):
            raise RecoveryBlocked(positive_erasure.MISMATCH)
        positive_erasure_count += len(removal.authorizations)
        if entry.positive_progress_count is None:
            if removal.progress:
                raise RecoveryBlocked(positive_erasure_recovery.LEGACY)
        elif (
            len(removal.progress) != entry.positive_progress_count
            or _binding_digest(removal.progress) != entry.positive_progress_sha256
        ):
            raise RecoveryBlocked(positive_erasure_recovery.MISMATCH)
        positive_progress_count += len(removal.progress)
        if entry.positive_expiry_count is not None:
            positive_expiry = expiry_evidence(
                candidate,
                entry.tenant_id,
                verified_retained_digests=removal.retained_expiry_digests,
            )
            if len(positive_expiry) < entry.positive_expiry_count:
                raise RecoveryBlocked(MISSING_POSITIVE_EXPIRY)
            if (
                len(positive_expiry) != entry.positive_expiry_count
                or _binding_digest(positive_expiry) != entry.positive_expiry_sha256
            ):
                raise RecoveryBlocked(POSITIVE_EXPIRY_MISMATCH)
            positive_expiry_count += len(positive_expiry)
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
        holds, active = _hold_evidence(candidate, entry.tenant_id)
        hold_count = len(holds)
        if entry.investigation_hold_count is None:
            # Earlier records cannot establish hold absence in an unseen audit suffix.
            if holds or end != len(entry.audit_hashes):
                raise RecoveryBlocked("investigation_hold_record_required")
        elif hold_count < entry.investigation_hold_count:
            raise RecoveryBlocked("missing_investigation_hold_revision")
        elif (
            hold_count != entry.investigation_hold_count
            or _binding_digest(holds) != entry.investigation_hold_sha256
        ):
            raise RecoveryBlocked("investigation_hold_revision_mismatch")
        investigation_hold_count += hold_count
        active_investigation_hold_count += active
        retirements = retirement_evidence(
            candidate,
            entry.tenant_id,
            bind_failure_history=record.version >= 8,
            verified_detectors=removal.detectors,
        )
        if entry.investigation_retirement_count is None:
            if retirements or end != len(entry.audit_hashes):
                raise RecoveryBlocked("investigation_retirement_record_required")
        elif len(retirements) < entry.investigation_retirement_count:
            raise RecoveryBlocked("missing_investigation_retirement_receipt")
        elif (
            len(retirements) != entry.investigation_retirement_count
            or _binding_digest(retirements) != entry.investigation_retirement_sha256
        ):
            raise RecoveryBlocked("investigation_retirement_receipt_mismatch")
        investigation_retirement_count += len(retirements)
        if entry.positive_expiry_count is None:
            _require_supported_expiry(candidate, entry.tenant_id)
            if end != len(entry.audit_hashes):
                raise RecoveryBlocked(POSITIVE_EXPIRY_LEGACY)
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
        investigation_hold_count,
        active_investigation_hold_count,
        investigation_retirement_count,
        positive_expiry_count,
        positive_erasure_count,
        positive_progress_count,
        configuration_approval_count,
        configuration_erasure_count,
        identity_approval_count,
        device_erasure_count,
        audit_epoch_seal_count,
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
