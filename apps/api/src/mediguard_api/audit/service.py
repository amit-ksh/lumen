"""Append/verify only: no application interface rewrites audit history."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated, Final, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.tenancy.repository import TenantScope

ZERO_HASH = "0" * 64
FieldName = Annotated[str, Field(min_length=1, max_length=48, pattern=r"^[a-z][a-z0-9_]*$")]
INVESTIGATION_ERASURE_ACTION: Final = "retention.investigation_content_erased"
INVESTIGATION_ERASURE_RESOURCE: Final = "investigation_retirement"
InvestigationRetirementHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
POSITIVE_EXPIRY_ACTION: Final = "retention.positive_evidence_approved"
POSITIVE_EXPIRY_RESOURCE: Final = "positive_evidence_expiry"
PositiveEvidenceApprovalHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
POSITIVE_ERASURE_ACTION: Final = "retention.positive_evidence_erasure_authorized"
POSITIVE_ERASURE_RESOURCE: Final = "positive_evidence_erasure"
POSITIVE_CHUNK_ACTION: Final = "retention.positive_erasure_chunk"
POSITIVE_CHUNK_RESOURCE: Final = "positive_erasure_chunk"
CONFIGURATION_APPROVAL_ACTION: Final = "retention.configuration_revision_approved"
CONFIGURATION_APPROVAL_RESOURCE: Final = "configuration_retention_approval"
CONFIGURATION_ERASURE_ACTION: Final = "retention.configuration_revision_erased"
CONFIGURATION_ERASURE_RESOURCE: Final = "configuration_revision_erasure"
AUDIT_EPOCH_SEAL_ACTION: Final = "retention.audit_epoch_sealed"
AUDIT_EPOCH_SEAL_RESOURCE: Final = "audit_epoch_seal"
AuditEpochSealHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
DEVICE_ERASURE_ACTION: Final = "retention.device_content_erased"
DEVICE_ERASURE_RESOURCE: Final = "device_identity_erasure"
DeviceErasureHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
IDENTITY_APPROVAL_ACTION: Final = "retention.identity_approved"
IDENTITY_APPROVAL_RESOURCE: Final = "identity_retention_approval"
IdentityApprovalHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
ConfigurationApprovalHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
PositiveEvidenceErasureHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]

AuditAction = Literal[
    "tenant.created",
    "tenant.updated",
    "tenant.suspended",
    "tenant.resumed",
    "user.created",
    "user.updated",
    "user.deactivated",
    "auth.login",
    "auth.logout",
    "auth.mfa_verified",
    "auth.oidc_login",
    "mfa.enrolled",
    "mfa.removed",
    "mfa.policy_updated",
    "oidc_provider.created",
    "oidc_provider.updated",
    "oidc_provider.deleted",
    "oidc_identity.linked",
    "oidc_identity.unlinked",
    "session.revoked",
    "session.rotated",
    "sensor.created",
    "sensor.updated",
    "sensor.gap_opened",
    "sensor.gap_recovered",
    "sensor.token_rotated",
    "sensor.token_revoked",
    "sensor_certificate.issued",
    "sensor_certificate.revoked",
    "source.registered",
    "source.completed",
    "source.windows_finalized",
    "ingest.recorded",
    "dns.ingest_recorded",
    "dns.alert_created",
    "dns.alert_evidence_added",
    "identity.ingest_recorded",
    "binding.created",
    "binding.published",
    "import.previewed",
    "import.applied",
    "binding_suggestion.approved",
    "binding_suggestion.rejected",
    "device.created",
    "device.updated",
    "device.archived",
    "segment.created",
    "segment.updated",
    "segment.archived",
    "segment.restored",
    "mapping.created",
    "mapping.published",
    "baseline.published",
    "baseline.retired",
    "incident.created",
    "alert.created",
    "alert.evidence_added",
    "incident.alert_linked",
    "incident.note_added",
    "incident.status_changed",
    "incident.reopened",
    "incident.retention_hold_changed",
    "incident.assigned",
    "audit.verified",
    "settings.updated",
    "export.prepared",
    "saved_filter.created",
    "saved_filter.updated",
    "saved_filter.deleted",
    "saved_filter.retention_policy_updated",
    "saved_filter.retention_applied",
    "retention.policy_updated",
    "retention.started",
    "retention.progress",
    "retention.completed",
    "retention.failed",
    "retention.retry_scheduled",
    "retention.retried",
    "retention.sessions_removed",
    "retention.credential_proofs_erased",
    "retention.heartbeat_diagnostics_erased",
    "retention.dns_observations_erased",
    "retention.identity_observations_erased",
    "retention.investigation_content_erased",
    "retention.positive_evidence_approved",
    "retention.positive_evidence_erasure_authorized",
    "retention.positive_erasure_chunk",
    "retention.configuration_revision_approved",
    "retention.configuration_revision_erased",
    "retention.identity_approved",
    "retention.device_content_erased",
    "retention.audit_epoch_sealed",
]
ResourceType = Literal[
    "tenant",
    "user",
    "session",
    "mfa_factor",
    "oidc_provider",
    "oidc_identity",
    "sensor",
    "sensor_gap_episode",
    "sensor_certificate",
    "source_session",
    "source_completion",
    "ingest_batch",
    "dns_ingest",
    "dns_alert",
    "identity_ingest",
    "device_binding",
    "import_batch",
    "binding_suggestion",
    "device",
    "segment",
    "mapping",
    "baseline",
    "incident",
    "network_incident",
    "sensor_incident",
    "manual_incident",
    "signal_incident",
    "signal_alert",
    "alert",
    "audit",
    "workspace_settings",
    "metadata_export",
    "saved_filter",
    "saved_filter_retention_policy",
    "saved_filter_retention_run",
    "investigation_retention_hold",
    "investigation_retirement",
    "positive_evidence_expiry",
    "positive_evidence_erasure",
    "positive_erasure_chunk",
    "configuration_retention_approval",
    "configuration_revision_erasure",
    "identity_retention_approval",
    "device_identity_erasure",
    "audit_epoch_seal",
    "retention_policy",
    "retention_run",
    "session_retention_run",
    "credential_retention_run",
    "heartbeat_retention_run",
    "dns_retention_run",
    "identity_retention_run",
]


class ExportAudit(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    resource: Literal["events", "incidents"]
    record_count: int = Field(ge=1, le=100, strict=True)
    selection_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")
    content_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")
    columns_version: Literal[1]


class AuditMetadataBase(BaseModel):
    """Minimized facts only; never content, secrets or original request rows."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    outcome: Literal["success", "denied"] = "success"
    fields_changed: tuple[FieldName, ...] = Field(default=(), max_length=16)
    reason_code: Literal[
        "user_requested",
        "session_expired",
        "credential_revoked",
        "baseline_approved",
        "demo_seed",
        "synthetic_test",
        "invalid_credentials",
        "access_changed",
        "deterministic_rule",
        "retention_approved",
        "tenant_suspended",
        "operator_request",
        "mfa_failed",
        "invalid_challenge",
        "oidc_denied",
    ] = "user_requested"


class AuditMetadata(AuditMetadataBase):
    export: ExportAudit | None = None
    investigation_retirement_sha256: InvestigationRetirementHash | None = None
    positive_evidence_approval_sha256: PositiveEvidenceApprovalHash | None = None
    positive_evidence_erasure_sha256: PositiveEvidenceErasureHash | None = None
    configuration_approval_sha256: ConfigurationApprovalHash | None = None
    configuration_erasure_sha256: ConfigurationApprovalHash | None = None
    identity_approval_sha256: IdentityApprovalHash | None = None
    device_erasure_sha256: DeviceErasureHash | None = None
    audit_epoch_seal_sha256: AuditEpochSealHash | None = None


class AuditActor(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    actor_type: Literal["user", "system"]
    user_id: UUID | None = None

    @model_validator(mode="after")
    def identity(self) -> "AuditActor":
        if (self.actor_type == "user") != (self.user_id is not None):
            raise ValueError("Actor type and identity must agree")
        return self


class Verification(BaseModel):
    valid: bool
    checked_count: int
    failure_code: (
        Literal[
            "missing_head", "sequence_gap", "hash_mismatch", "head_mismatch", "verification_limit"
        ]
        | None
    ) = None


def hash_entry(event: AuditEvent) -> str:
    content = {
        "encoding_version": event.encoding_version,
        "id": str(event.id),
        "tenant_id": str(event.tenant_id),
        "sequence": event.sequence,
        "actor_type": event.actor_type,
        "actor_id": str(event.user_actor_id) if event.user_actor_id else None,
        "action": event.action,
        "resource_type": event.resource_type,
        "resource_id": str(event.resource_id),
        "occurred_at": event.occurred_at.astimezone(UTC)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z"),
        "request_id": str(event.request_id),
        "metadata": event.details,
        "previous_hash": event.previous_hash,
    }
    return hashlib.sha256(
        json.dumps(
            content, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()


def append_audit(
    session: Session,
    scope: TenantScope,
    *,
    actor: AuditActor,
    action: AuditAction,
    resource_type: ResourceType,
    resource_id: UUID,
    request_id: UUID,
    metadata: AuditMetadata | None = None,
    event_id: UUID | None = None,
) -> AuditEvent:
    has_export = metadata is not None and metadata.export is not None
    if (action == "export.prepared") != has_export or (action == "export.prepared") != (
        resource_type == "metadata_export"
    ):
        raise ValueError("Export audit action, resource and metadata must agree")
    has_erasure = metadata is not None and metadata.investigation_retirement_sha256 is not None
    erasure = action == INVESTIGATION_ERASURE_ACTION
    if erasure != has_erasure or erasure != (resource_type == INVESTIGATION_ERASURE_RESOURCE):
        raise ValueError("Investigation erasure audit action, resource and metadata must agree")
    has_positive_approval = (
        metadata is not None and metadata.positive_evidence_approval_sha256 is not None
    )
    positive_approval = action == POSITIVE_EXPIRY_ACTION
    if positive_approval != has_positive_approval or positive_approval != (
        resource_type == POSITIVE_EXPIRY_RESOURCE
    ):
        raise ValueError("Positive evidence approval action, resource and metadata must agree")
    positive_erasure = action == POSITIVE_ERASURE_ACTION
    has_positive_erasure = (
        metadata is not None and metadata.positive_evidence_erasure_sha256 is not None
    )
    positive_chunk = action == POSITIVE_CHUNK_ACTION
    if (
        (positive_erasure or positive_chunk) != has_positive_erasure
        or positive_erasure != (resource_type == POSITIVE_ERASURE_RESOURCE)
        or positive_chunk != (resource_type == POSITIVE_CHUNK_RESOURCE)
    ):
        raise ValueError("Positive evidence erasure action, resource and metadata must agree")
    configuration = action == CONFIGURATION_APPROVAL_ACTION
    has_configuration = metadata is not None and metadata.configuration_approval_sha256 is not None
    if configuration != has_configuration or configuration != (
        resource_type == CONFIGURATION_APPROVAL_RESOURCE
    ):
        raise ValueError("Configuration approval action, resource and metadata must agree")
    configuration_erasure = action == CONFIGURATION_ERASURE_ACTION
    has_configuration_erasure = (
        metadata is not None and metadata.configuration_erasure_sha256 is not None
    )
    if configuration_erasure != has_configuration_erasure or configuration_erasure != (
        resource_type == CONFIGURATION_ERASURE_RESOURCE
    ):
        raise ValueError("Configuration erasure action, resource and metadata must agree")
    identity_approval = action == IDENTITY_APPROVAL_ACTION
    has_identity = metadata is not None and metadata.identity_approval_sha256 is not None
    if identity_approval != has_identity or identity_approval != (
        resource_type == IDENTITY_APPROVAL_RESOURCE
    ):
        raise ValueError("Identity approval action, resource and metadata must agree")
    device_erasure = action == DEVICE_ERASURE_ACTION
    has_device_erasure = metadata is not None and metadata.device_erasure_sha256 is not None
    if device_erasure != has_device_erasure or device_erasure != (
        resource_type == DEVICE_ERASURE_RESOURCE
    ):
        raise ValueError("Device erasure action, resource and metadata must agree")
    epoch_seal = action == AUDIT_EPOCH_SEAL_ACTION
    has_epoch_seal = metadata is not None and metadata.audit_epoch_seal_sha256 is not None
    if epoch_seal != has_epoch_seal or epoch_seal != (resource_type == AUDIT_EPOCH_SEAL_RESOURCE):
        raise ValueError("Audit epoch seal action, resource and metadata must agree")
    if (
        erasure
        or positive_approval
        or positive_erasure
        or positive_chunk
        or configuration
        or configuration_erasure
        or identity_approval
        or device_erasure
        or epoch_seal
    ) and (
        actor.actor_type != ("system" if positive_chunk else "user")
        or metadata is None
        or metadata.outcome != "success"
        or metadata.reason_code != "retention_approved"
        or metadata.fields_changed
    ):
        raise ValueError("Retention audit requires an administrator approval")
    if not session.in_transaction():
        raise RuntimeError("Audit append requires the caller's domain transaction")
    head = session.scalar(
        select(AuditHead)
        .where(AuditHead.tenant_id == scope.tenant_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    if head is None:
        raise RuntimeError("Tenant audit head is missing")
    event = AuditEvent(
        id=event_id if event_id is not None else uuid4(),
        tenant_id=scope.tenant_id,
        sequence=head.last_sequence + 1,
        encoding_version=1,
        actor_type=actor.actor_type,
        user_actor_id=actor.user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        occurred_at=datetime.now(UTC),
        request_id=request_id,
        details=(metadata or AuditMetadata()).model_dump(mode="json", exclude_none=True),
        previous_hash=head.last_hash,
    )
    event.entry_hash = hash_entry(event)
    session.add(event)
    head.last_sequence = event.sequence
    head.last_hash = event.entry_hash
    session.flush()
    return event


def list_audit_events(
    session: Session, scope: TenantScope, *, after_sequence: int = 0, limit: int = 100
) -> list[AuditEvent]:
    if not 0 <= after_sequence <= 2**63 - 1 or not 1 <= limit <= 100:
        raise ValueError("Invalid audit page bounds")
    return list(
        session.scalars(
            select(AuditEvent)
            .where(AuditEvent.tenant_id == scope.tenant_id, AuditEvent.sequence > after_sequence)
            .order_by(AuditEvent.sequence)
            .limit(limit)
        )
    )


def verify_chain(
    session: Session,
    scope: TenantScope,
    *,
    max_entries: int = 10_000,
    read_only_snapshot: bool = False,
) -> Verification:
    if not 1 <= max_entries <= 10_000:
        raise ValueError("Verification limit must be between 1 and 10000")
    query = select(AuditHead).where(AuditHead.tenant_id == scope.tenant_id)
    if read_only_snapshot:
        state = session.execute(
            text(
                "SELECT current_setting('transaction_read_only'), "
                "current_setting('transaction_isolation')"
            )
        ).one()
        if tuple(state) != ("on", "repeatable read"):
            raise ValueError("Audit verification requires a read-only repeatable-read snapshot")
    else:
        # A normal reader needs a shared head lock for a stable verification end.
        query = query.with_for_update(read=True)
    head = session.scalar(query.execution_options(populate_existing=True))
    if head is None:
        return Verification(valid=False, checked_count=0, failure_code="missing_head")
    if head.last_sequence > max_entries:
        return Verification(valid=False, checked_count=0, failure_code="verification_limit")
    events = list(
        session.scalars(
            select(AuditEvent)
            .where(AuditEvent.tenant_id == scope.tenant_id)
            .order_by(AuditEvent.sequence)
            .limit(max_entries + 1)
        )
    )
    previous = ZERO_HASH
    for index, event in enumerate(events, start=1):
        if event.sequence != index:
            return Verification(valid=False, checked_count=index - 1, failure_code="sequence_gap")
        if event.previous_hash != previous or event.entry_hash != hash_entry(event):
            return Verification(valid=False, checked_count=index - 1, failure_code="hash_mismatch")
        previous = event.entry_hash
    if len(events) != head.last_sequence or previous != head.last_hash:
        return Verification(valid=False, checked_count=len(events), failure_code="head_mismatch")
    return Verification(valid=True, checked_count=len(events))
