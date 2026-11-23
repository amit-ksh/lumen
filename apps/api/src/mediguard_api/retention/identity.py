"""Observed identity dependencies for the administrator retention review."""

from typing import Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api.audit.models import AuditEvent
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.baselines.models import Baseline, BaselinePeer
from mediguard_api.detection.models import NetworkAlert, NetworkIncident
from mediguard_api.detection.temporal_models import SourceWindowClock
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import EvaluationJob, IngestBatch, NetworkEvent
from mediguard_api.inventory.models import Device, DeviceMapping
from mediguard_api.retention.guards import source_is_active
from mediguard_api.retention.models import (
    PositiveEvidenceExpiry,
    PositiveEvidenceExpirySource,
    RetentionRun,
)
from mediguard_api.retention.schemas import RetentionView
from mediguard_api.sources.models import SourceCompletion, SourceSession

IdentityKind = Literal["device", "source"]
DeviceDependency = Literal[
    "mapping_history",
    "baseline_history",
    "baseline_peer",
    "event_evidence",
    "network_alert",
    "network_incident",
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


class DeviceIdentityReview(RetentionView):
    tenant_id: UUID
    identity_id: UUID
    kind: Literal["device"] = "device"
    state: Literal["active", "archived"]
    retained_dependencies: list[DeviceDependency] = Field(max_length=7)


class SourceIdentityReview(RetentionView):
    tenant_id: UUID
    identity_id: UUID
    kind: Literal["source"] = "source"
    state: SourceState
    retained_dependencies: list[SourceDependency] = Field(max_length=8)


def _device_review(session: Session, tenant: UUID, identity: UUID) -> DeviceIdentityReview:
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
        "event_evidence": select(NetworkEvent.id)
        .where(
            NetworkEvent.tenant_id == tenant,
            NetworkEvent.device_id == identity,
        )
        .exists(),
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
        "audit_history": _audit(tenant, identity, "device"),
    }
    row = (
        session.execute(
            select(Device.archived_at, *(probe.label(key) for key, probe in pins.items())).where(
                Device.tenant_id == tenant,
                Device.id == identity,
            ),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return DeviceIdentityReview(
        tenant_id=tenant,
        identity_id=identity,
        state="archived" if row["archived_at"] is not None else "active",
        retained_dependencies=[key for key in pins if row[key]],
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


def _source_review(session: Session, tenant: UUID, identity: UUID) -> SourceIdentityReview:
    pins: dict[SourceDependency, ColumnElement[bool]] = {
        "completion": select(SourceCompletion.id)
        .where(
            SourceCompletion.tenant_id == tenant,
            SourceCompletion.source_session_id == identity,
        )
        .exists(),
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
                *(probe.label(key) for key, probe in pins.items()),
            )
            .select_from(SourceSession)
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
    return SourceIdentityReview(
        tenant_id=tenant,
        identity_id=identity,
        state=state,
        retained_dependencies=[key for key in pins if row[key]],
    )


def review(
    context: AuthContext, kind: IdentityKind, identity: UUID
) -> DeviceIdentityReview | SourceIdentityReview:
    require_admin(context)
    session = context.session
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    tenant = context.identity.scope.tenant_id
    if kind == "device":
        return _device_review(session, tenant, identity)
    return _source_review(session, tenant, identity)
