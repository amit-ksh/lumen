"""Observed identity dependencies for the administrator retention review."""

from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field
from sqlalchemy import case, or_, select, text, true
from sqlalchemy.engine import RowMapping
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.selectable import Subquery

from mediguard_api.audit.models import AuditEvent
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.baselines.models import Baseline, BaselinePeer
from mediguard_api.detection.models import NetworkAlert, NetworkIncident
from mediguard_api.detection.temporal_models import SourceWindowClock
from mediguard_api.dns.models import DnsObservation
from mediguard_api.errors import ApiError
from mediguard_api.identity.models import (
    DeviceHardwareBinding,
    IdentityObservation,
    IdentityRuleEvaluation,
)
from mediguard_api.imports.models import BindingSuggestion, ExternalAssetAttribute
from mediguard_api.ingestion.models import EvaluationJob, IngestBatch, NetworkEvent
from mediguard_api.inventory.models import Device, DeviceMapping
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.guards import source_is_active
from mediguard_api.retention.identity_binding import (
    IdentityKind,
    IdentityReviewBinding,
    device_evidence,
    device_rows,
    review_binding,
    source_rows,
)
from mediguard_api.retention.models import (
    IdentityRetentionApproval,
    PositiveEvidenceErasure,
    PositiveEvidenceExpiry,
    PositiveEvidenceExpirySource,
    RetentionPolicyRevision,
    RetentionRun,
)
from mediguard_api.retention.positive_erasure import authorization_audit
from mediguard_api.retention.positive_erasure_progress import verify_stage
from mediguard_api.retention.schemas import RetentionDays, RetentionView
from mediguard_api.signals.models import SignalAlert, SignalIncident
from mediguard_api.sources.models import SourceCompletion, SourceSession

DeviceDependency = Literal[
    "mapping_history",
    "baseline_history",
    "baseline_peer",
    "event_evidence",
    "network_alert",
    "network_incident",
    "dns_evidence",
    "passive_identity",
    "external_import",
    "audit_history",
]
SourceDependency = Literal[
    "completion",
    "ingest_batch",
    "event_evidence",
    "source_clock",
    "evaluation_work",
    "retention_run",
    "positive_expiry",
    "audit_history",
]
SourceState = Literal["registered", "completion_recorded", "replay_fenced"]


IdentityTimingStatus = Literal[
    "policy_disabled",
    "awaiting_archive",
    "awaiting_finalization",
    "age_not_reached",
    "age_reached",
]


class IdentityTiming(RetentionView):
    status: IdentityTimingStatus
    policy_version: int = Field(ge=0, le=2**31 - 1)
    retention_days: RetentionDays | None
    age_basis_at: AwareDatetime | None
    review_after: AwareDatetime | None


def _policy(tenant: UUID) -> Subquery:
    return (
        select(
            RetentionPolicyRevision.version.label("policy_version"),
            RetentionPolicyRevision.approved_at.label("policy_approved_at"),
            RetentionPolicyRevision.archived_device_days,
            RetentionPolicyRevision.completed_source_identity_days,
        )
        .where(RetentionPolicyRevision.tenant_id == tenant)
        .order_by(RetentionPolicyRevision.version.desc())
        .limit(1)
        .subquery()
    )


def _timing(
    row: RowMapping,
    field: Literal["archived_device_days", "completed_source_identity_days"],
    clock: datetime | None,
    pending: Literal["awaiting_archive", "awaiting_finalization"],
    now: datetime,
) -> IdentityTiming:
    approved_at = row["policy_approved_at"]
    if approved_at is not None and server_time(approved_at) > now:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    days = row[field]
    basis = deadline = None
    status: IdentityTimingStatus = "policy_disabled"
    clock = server_time(clock) if clock is not None else None
    if clock is not None and clock > now:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    if days is not None:
        status = pending
        if clock is not None:
            basis = clock
            try:
                deadline = basis + timedelta(days=days)
            except OverflowError:
                raise ApiError(503, "clock_not_ready", "Server clock is not ready") from None
            status = "age_reached" if now >= deadline else "age_not_reached"
    return IdentityTiming(
        status=status,
        policy_version=row["policy_version"] or 0,
        retention_days=days,
        age_basis_at=basis,
        review_after=deadline,
    )


class IdentityApprovalDiscovery(RetentionView):
    status: Literal["ineligible", "ready", "approved"] = "ineligible"
    latest_id: UUID | None = None
    matching_id: UUID | None = None


class IdentityReview(RetentionView):
    approval: IdentityApprovalDiscovery = Field(default_factory=IdentityApprovalDiscovery)


class DeviceIdentityReview(IdentityReview):
    tenant_id: UUID
    identity_id: UUID
    kind: Literal["device"] = "device"
    state: Literal["active", "archived", "erased"]
    retained_dependencies: list[DeviceDependency] = Field(max_length=10)
    timing: IdentityTiming
    binding: IdentityReviewBinding


class SourceIdentityReview(IdentityReview):
    tenant_id: UUID
    identity_id: UUID
    kind: Literal["source"] = "source"
    state: SourceState
    retained_dependencies: list[SourceDependency] = Field(max_length=8)
    timing: IdentityTiming
    binding: IdentityReviewBinding


def _device_review(
    session: Session, tenant: UUID, identity: UUID, now: datetime
) -> DeviceIdentityReview:
    policy = _policy(tenant)
    pins: dict[DeviceDependency, ColumnElement[bool]] = {
        "mapping_history": select(DeviceMapping.id)
        .where(
            DeviceMapping.tenant_id == tenant,
            DeviceMapping.device_id == identity,
        )
        .exists(),
        "baseline_history": select(Baseline.id)
        .where(
            Baseline.tenant_id == tenant,
            Baseline.device_id == identity,
        )
        .exists(),
        "baseline_peer": select(BaselinePeer.id)
        .where(
            BaselinePeer.tenant_id == tenant,
            BaselinePeer.peer_device_id == identity,
        )
        .exists(),
        "event_evidence": device_evidence(tenant, identity).exists(),
        "network_alert": select(NetworkAlert.id)
        .where(
            NetworkAlert.tenant_id == tenant,
            NetworkAlert.device_id == identity,
        )
        .exists(),
        "network_incident": select(NetworkIncident.id)
        .where(
            NetworkIncident.tenant_id == tenant,
            NetworkIncident.device_id == identity,
        )
        .exists(),
        "dns_evidence": select(DnsObservation.id)
        .where(DnsObservation.tenant_id == tenant, DnsObservation.device_id == identity)
        .exists()
        | select(SignalAlert.id)
        .where(SignalAlert.tenant_id == tenant, SignalAlert.device_id == identity)
        .exists()
        | select(SignalIncident.id)
        .where(SignalIncident.tenant_id == tenant, SignalIncident.device_id == identity)
        .exists(),
        "passive_identity": select(IdentityObservation.id)
        .where(IdentityObservation.tenant_id == tenant, IdentityObservation.device_id == identity)
        .exists()
        | select(DeviceHardwareBinding.id)
        .where(
            DeviceHardwareBinding.tenant_id == tenant, DeviceHardwareBinding.device_id == identity
        )
        .exists()
        | select(IdentityRuleEvaluation.id)
        .where(
            IdentityRuleEvaluation.tenant_id == tenant,
            IdentityRuleEvaluation.device_id == identity,
        )
        .exists(),
        "external_import": select(ExternalAssetAttribute.id)
        .where(
            ExternalAssetAttribute.tenant_id == tenant, ExternalAssetAttribute.device_id == identity
        )
        .exists()
        | select(BindingSuggestion.id)
        .where(BindingSuggestion.tenant_id == tenant, BindingSuggestion.device_id == identity)
        .exists(),
        "audit_history": _audit(tenant, identity, "device"),
    }
    row = (
        session.execute(
            select(
                Device.archived_at,
                Device.created_at,
                Device.erasure_id,
                policy,
                case(
                    (
                        (policy.c.archived_device_days.is_not(None))
                        & Device.archived_at.is_not(None)
                        & Device.erasure_id.is_(None),
                        device_rows(tenant, identity),
                    ),
                ).label("identity_snapshot"),
                *(probe.label(key) for key, probe in pins.items()),
            )
            .select_from(Device)
            .outerjoin(policy, true())
            .where(Device.tenant_id == tenant, Device.id == identity),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    archived = row["archived_at"]
    if archived is not None and server_time(archived) < server_time(row["created_at"]):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    state: Literal["active", "archived", "erased"] = (
        "erased"
        if row["erasure_id"] is not None
        else "archived"
        if archived is not None
        else "active"
    )
    timing = _timing(row, "archived_device_days", archived, "awaiting_archive", now)
    return DeviceIdentityReview(
        tenant_id=tenant,
        identity_id=identity,
        state=state,
        retained_dependencies=[key for key in pins if row[key]],
        timing=timing,
        binding=IdentityReviewBinding(status="erased")
        if state == "erased"
        else review_binding(
            row["identity_snapshot"],
            tenant,
            "device",
            identity,
            state,
            timing.model_dump(exclude={"status"}),
        ),
    )


def _audit(
    tenant: UUID, identity: UUID, resource: Literal["device", "source_session"]
) -> ColumnElement[bool]:
    return (
        select(AuditEvent.id)
        .where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.resource_type == resource,
            AuditEvent.resource_id == identity,
        )
        .exists()
    )


def _source_review(
    session: Session, tenant: UUID, identity: UUID, now: datetime
) -> SourceIdentityReview:
    policy = _policy(tenant)
    pins: dict[SourceDependency, ColumnElement[bool]] = {
        "completion": SourceCompletion.id.is_not(None),
        "ingest_batch": select(IngestBatch.id)
        .where(
            IngestBatch.tenant_id == tenant,
            IngestBatch.source_session_id == identity,
        )
        .exists(),
        "event_evidence": select(NetworkEvent.id)
        .where(
            NetworkEvent.tenant_id == tenant,
            NetworkEvent.source_session_id == identity,
        )
        .exists(),
        "source_clock": select(SourceWindowClock.source_session_id)
        .where(
            SourceWindowClock.tenant_id == tenant,
            SourceWindowClock.source_session_id == identity,
        )
        .exists(),
        "evaluation_work": select(EvaluationJob.id)
        .where(
            EvaluationJob.tenant_id == tenant,
            EvaluationJob.source_session_id == identity,
        )
        .exists(),
        "retention_run": select(RetentionRun.id)
        .where(
            RetentionRun.tenant_id == tenant,
            RetentionRun.source_session_id == identity,
        )
        .exists(),
        "positive_expiry": or_(
            select(PositiveEvidenceExpirySource.source_session_id)
            .where(
                PositiveEvidenceExpirySource.tenant_id == tenant,
                PositiveEvidenceExpirySource.source_session_id == identity,
            )
            .exists(),
            select(PositiveEvidenceExpiry.id)
            .where(
                PositiveEvidenceExpiry.tenant_id == tenant,
                PositiveEvidenceExpiry.review_source_id == identity,
            )
            .exists(),
        ),
        "audit_history": _audit(tenant, identity, "source_session"),
    }
    # Fenced sources still hold evidence and receipts. Probe them without active-read filters.
    row = (
        session.execute(
            select(
                source_is_active(tenant, identity).label("replay_open"),
                SourceSession.created_at,
                SourceCompletion.id.label("completion_id"),
                SourceCompletion.completed_at,
                SourceWindowClock.completion_id.label("clock_completion_id"),
                SourceWindowClock.finalized_at,
                policy,
                case(
                    (
                        (policy.c.completed_source_identity_days.is_not(None))
                        & SourceWindowClock.finalized_at.is_not(None),
                        source_rows(tenant, identity),
                    ),
                ).label("identity_snapshot"),
                *(probe.label(key) for key, probe in pins.items()),
            )
            .select_from(SourceSession)
            .outerjoin(
                SourceCompletion,
                (SourceCompletion.tenant_id == tenant)
                & (SourceCompletion.source_session_id == identity),
            )
            .outerjoin(
                SourceWindowClock,
                (SourceWindowClock.tenant_id == tenant)
                & (SourceWindowClock.source_session_id == identity),
            )
            .outerjoin(policy, true())
            .where(SourceSession.tenant_id == tenant, SourceSession.id == identity),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    state: SourceState = "registered"
    if not row["replay_open"]:
        state = "replay_fenced"
    elif row["completion"]:
        state = "completion_recorded"
    finalized = row["finalized_at"]
    if finalized is not None and (
        row["completion_id"] is None
        or row["clock_completion_id"] != row["completion_id"]
        or not server_time(row["created_at"])
        <= server_time(row["completed_at"])
        <= server_time(finalized)
    ):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    timing = _timing(row, "completed_source_identity_days", finalized, "awaiting_finalization", now)
    return SourceIdentityReview(
        tenant_id=tenant,
        identity_id=identity,
        state=state,
        retained_dependencies=[key for key in pins if row[key]],
        timing=timing,
        binding=review_binding(
            row["identity_snapshot"],
            tenant,
            "source",
            identity,
            state,
            timing.model_dump(exclude={"status"}),
        ),
    )


def _source_cleanup_complete(session: Session, tenant: UUID, identity_id: UUID) -> bool:
    ordinary = select(RetentionRun.id).where(
        RetentionRun.tenant_id == tenant,
        RetentionRun.source_session_id == identity_id,
        RetentionRun.state == "done",
    )
    if session.scalar(select(ordinary.exists())):
        return True
    member, erasure = PositiveEvidenceExpirySource, PositiveEvidenceErasure
    row = session.scalar(
        select(erasure)
        .join(
            member,
            (member.tenant_id == erasure.tenant_id) & (member.expiry_id == erasure.expiry_id),
        )
        .where(erasure.tenant_id == tenant, member.source_session_id == identity_id)
    )
    if row is None:
        return False
    stage = verify_stage(session, row, authorization_audit(session, tenant, row.id))
    return stage.journal.phase == len(stage.receipt.phase_manifest)


def _protected(session: Session, reviewed: DeviceIdentityReview | SourceIdentityReview) -> bool:
    dependencies = set(reviewed.retained_dependencies)
    if reviewed.kind == "device":
        return reviewed.state != "archived" or bool(
            dependencies
            & {
                "baseline_peer",
                "event_evidence",
                "network_alert",
                "network_incident",
                "dns_evidence",
                "passive_identity",
                "external_import",
            }
        )
    return (
        reviewed.state != "replay_fenced"
        or not {"completion", "source_clock"} <= dependencies
        or bool(dependencies & {"ingest_batch", "event_evidence", "evaluation_work"})
        or not _source_cleanup_complete(session, reviewed.tenant_id, reviewed.identity_id)
    )


def _approval_discovery(
    session: Session, reviewed: DeviceIdentityReview | SourceIdentityReview
) -> IdentityApprovalDiscovery:
    row = IdentityRetentionApproval
    target = row.device_id if reviewed.kind == "device" else row.source_session_id
    owned = select(row.id).where(
        row.tenant_id == reviewed.tenant_id, target == reviewed.identity_id
    )
    latest = session.scalar(
        owned.join(
            AuditEvent, (AuditEvent.tenant_id == row.tenant_id) & (AuditEvent.id == row.audit_id)
        )
        .order_by(AuditEvent.sequence.desc())
        .limit(1)
    )
    digest = reviewed.binding.review_sha256
    if reviewed.timing.status != "age_reached" or digest is None or _protected(session, reviewed):
        return IdentityApprovalDiscovery(latest_id=latest)
    matching = session.scalar(owned.where(row.review_sha256 == digest))
    return IdentityApprovalDiscovery(
        status="approved" if matching is not None else "ready",
        latest_id=latest,
        matching_id=matching,
    )


def review(
    context: AuthContext, kind: IdentityKind, identity: UUID, *, now: datetime | None = None
) -> DeviceIdentityReview | SourceIdentityReview:
    require_admin(context)
    session = context.session
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    session.execute(text("SET LOCAL TIME ZONE 'UTC'"))
    tenant = context.identity.scope.tenant_id
    now = server_time(context.runtime.clock()) if now is None else now
    reviewed = (
        _device_review(session, tenant, identity, now)
        if kind == "device"
        else _source_review(session, tenant, identity, now)
    )
    return reviewed.model_copy(update={"approval": _approval_discovery(session, reviewed)})
