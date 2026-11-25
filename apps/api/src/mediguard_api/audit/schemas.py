"""Bounded audit projections; bigint positions never become browser numbers."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from mediguard_api.audit.service import (
    AUDIT_EPOCH_SEAL_ACTION,
    AUDIT_EPOCH_SEAL_RESOURCE,
    CONFIGURATION_APPROVAL_ACTION,
    CONFIGURATION_APPROVAL_RESOURCE,
    CONFIGURATION_ERASURE_ACTION,
    CONFIGURATION_ERASURE_RESOURCE,
    DEVICE_ERASURE_ACTION,
    DEVICE_ERASURE_RESOURCE,
    IDENTITY_APPROVAL_ACTION,
    IDENTITY_APPROVAL_RESOURCE,
    INVESTIGATION_ERASURE_ACTION,
    INVESTIGATION_ERASURE_RESOURCE,
    POSITIVE_CHUNK_ACTION,
    POSITIVE_CHUNK_RESOURCE,
    POSITIVE_ERASURE_ACTION,
    POSITIVE_ERASURE_RESOURCE,
    POSITIVE_EXPIRY_ACTION,
    POSITIVE_EXPIRY_RESOURCE,
    AuditAction,
    AuditEpochSealHash,
    AuditMetadataBase,
    ConfigurationApprovalHash,
    DeviceErasureHash,
    ExportAudit,
    IdentityApprovalHash,
    InvestigationRetirementHash,
    PositiveEvidenceApprovalHash,
    PositiveEvidenceErasureHash,
    ResourceType,
)
from mediguard_api.auth.schemas import RequestContract
from mediguard_api.events.schemas import Cursor, EventQuery

Sequence = Annotated[str, Field(min_length=1, max_length=19, pattern=r"^(?:0|[1-9][0-9]{0,18})$")]
Hash = Annotated[str, Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")]


class AuditQuery(RequestContract):
    limit: int = Field(default=50, ge=1, le=100)
    after: Cursor | None = None
    action: AuditAction | None = None
    resource_type: ResourceType | None = None
    resource_id: UUID | None = None
    actor_id: UUID | None = None

    @field_validator("limit", mode="before")
    @classmethod
    def bounded_limit(cls, value: object) -> object:
        return EventQuery.page_limit(value)

    def canonical_filters(self) -> str:
        return self.model_dump_json(exclude={"limit", "after"})


class VerificationQuery(RequestContract):
    max_entries: int = Field(default=10_000, ge=1, le=10_000)

    @field_validator("max_entries", mode="before")
    @classmethod
    def bounded_limit(cls, value: object) -> object:
        if isinstance(value, str):
            if not value.isascii() or not value.isdecimal() or len(value) > 5:
                raise ValueError("Invalid verification limit")
            return int(value)
        if type(value) is not int:
            raise ValueError("Invalid verification limit")
        return value


class AuditView(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, json_schema_serialization_defaults_required=True
    )


class AuditMetadataView(AuditMetadataBase):
    # Responses carry every minimized fact; defaults cannot make wire fields optional.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class ExportAuditMetadataView(AuditMetadataView):
    export: ExportAudit


class InvestigationErasureAuditMetadataView(AuditMetadataView):
    investigation_retirement_sha256: InvestigationRetirementHash


class PositiveEvidenceApprovalAuditMetadataView(AuditMetadataView):
    positive_evidence_approval_sha256: PositiveEvidenceApprovalHash


class PositiveEvidenceErasureAuditMetadataView(AuditMetadataView):
    positive_evidence_erasure_sha256: PositiveEvidenceErasureHash


class ConfigurationApprovalAuditMetadataView(AuditMetadataView):
    configuration_approval_sha256: ConfigurationApprovalHash


class ConfigurationErasureAuditMetadataView(AuditMetadataView):
    configuration_erasure_sha256: ConfigurationApprovalHash


class IdentityApprovalAuditMetadataView(AuditMetadataView):
    identity_approval_sha256: IdentityApprovalHash


class DeviceErasureAuditMetadataView(AuditMetadataView):
    device_erasure_sha256: DeviceErasureHash


class AuditEpochSealAuditMetadataView(AuditMetadataView):
    audit_epoch_seal_sha256: AuditEpochSealHash


class AuditEventView(AuditView):
    id: UUID
    tenant_id: UUID
    sequence: Sequence
    encoding_version: Literal[1]
    actor_type: Literal["user", "system"]
    actor_id: UUID | None
    action: AuditAction
    resource_type: ResourceType
    resource_id: UUID
    occurred_at: AwareDatetime
    request_id: UUID
    metadata: (
        AuditMetadataView
        | ExportAuditMetadataView
        | InvestigationErasureAuditMetadataView
        | PositiveEvidenceApprovalAuditMetadataView
        | PositiveEvidenceErasureAuditMetadataView
        | ConfigurationApprovalAuditMetadataView
        | ConfigurationErasureAuditMetadataView
        | IdentityApprovalAuditMetadataView
        | DeviceErasureAuditMetadataView
        | AuditEpochSealAuditMetadataView
    )
    previous_hash: Hash
    entry_hash: Hash

    @model_validator(mode="after")
    def identity_and_sequence(self) -> "AuditEventView":
        if not 1 <= int(self.sequence) <= 2**63 - 1:
            raise ValueError("Invalid event sequence")
        if (self.actor_type == "user") != (self.actor_id is not None):
            raise ValueError("Invalid actor identity")
        erasure = self.action == INVESTIGATION_ERASURE_ACTION
        typed = isinstance(self.metadata, InvestigationErasureAuditMetadataView)
        if erasure != typed or erasure != (self.resource_type == INVESTIGATION_ERASURE_RESOURCE):
            raise ValueError("Invalid investigation erasure binding")
        positive_approval = self.action == POSITIVE_EXPIRY_ACTION
        positive_typed = isinstance(self.metadata, PositiveEvidenceApprovalAuditMetadataView)
        if positive_approval != positive_typed or positive_approval != (
            self.resource_type == POSITIVE_EXPIRY_RESOURCE
        ):
            raise ValueError("Invalid positive evidence approval binding")
        positive_erasure = self.action == POSITIVE_ERASURE_ACTION
        erasure_typed = isinstance(self.metadata, PositiveEvidenceErasureAuditMetadataView)
        positive_chunk = self.action == POSITIVE_CHUNK_ACTION
        if (
            (positive_erasure or positive_chunk) != erasure_typed
            or positive_erasure != (self.resource_type == POSITIVE_ERASURE_RESOURCE)
            or positive_chunk != (self.resource_type == POSITIVE_CHUNK_RESOURCE)
        ):
            raise ValueError("Invalid positive evidence erasure binding")
        configuration = self.action == CONFIGURATION_APPROVAL_ACTION
        configuration_typed = isinstance(self.metadata, ConfigurationApprovalAuditMetadataView)
        if configuration != configuration_typed or configuration != (
            self.resource_type == CONFIGURATION_APPROVAL_RESOURCE
        ):
            raise ValueError("Invalid configuration approval binding")
        configuration_erasure = self.action == CONFIGURATION_ERASURE_ACTION
        erasure_typed = isinstance(self.metadata, ConfigurationErasureAuditMetadataView)
        if configuration_erasure != erasure_typed or configuration_erasure != (
            self.resource_type == CONFIGURATION_ERASURE_RESOURCE
        ):
            raise ValueError("Invalid configuration erasure binding")
        identity_approval = self.action == IDENTITY_APPROVAL_ACTION
        identity_typed = isinstance(self.metadata, IdentityApprovalAuditMetadataView)
        if identity_approval != identity_typed or identity_approval != (
            self.resource_type == IDENTITY_APPROVAL_RESOURCE
        ):
            raise ValueError("Invalid identity approval binding")
        device_erasure = self.action == DEVICE_ERASURE_ACTION
        device_typed = isinstance(self.metadata, DeviceErasureAuditMetadataView)
        if device_erasure != device_typed or device_erasure != (
            self.resource_type == DEVICE_ERASURE_RESOURCE
        ):
            raise ValueError("Invalid device erasure binding")
        epoch_seal = self.action == AUDIT_EPOCH_SEAL_ACTION
        seal_typed = isinstance(self.metadata, AuditEpochSealAuditMetadataView)
        if epoch_seal != seal_typed or epoch_seal != (
            self.resource_type == AUDIT_EPOCH_SEAL_RESOURCE
        ):
            raise ValueError("Invalid audit epoch seal binding")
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
            self.actor_type != ("system" if positive_chunk else "user")
            or self.metadata.outcome != "success"
            or self.metadata.reason_code != "retention_approved"
            or self.metadata.fields_changed
        ):
            raise ValueError("Invalid retention approval audit")
        return self


class AuditPage(AuditView):
    items: tuple[AuditEventView, ...] = Field(max_length=100)
    next_cursor: Cursor | None


class AnchorStatusView(AuditView):
    """Database-recorded anchor state. The bucket is checked with `audit-verify-anchor`."""

    state: Literal["none", "current", "behind", "truncated", "mismatch"] = "none"
    anchor_count: int = Field(default=0, ge=0, le=1_000_000)
    anchored_sequence: Sequence | None = None
    anchored_at: AwareDatetime | None = None
    retain_until: AwareDatetime | None = None
    events_since_anchor: Sequence | None = None
    custody: Literal["local_lab_not_independent"] = "local_lab_not_independent"


class AnchorView(AuditView):
    anchor_index: int = Field(ge=1)
    last_sequence: Sequence
    last_hash: Hash
    object_key: str = Field(max_length=200)
    object_version: str = Field(max_length=200)
    retain_until: AwareDatetime
    anchored_at: AwareDatetime
    signature_key_id: str = Field(pattern=r"^[a-f0-9]{16}$")


class AnchorList(AuditView):
    status: AnchorStatusView
    items: tuple[AnchorView, ...] = Field(max_length=50)


class VerificationView(AuditView):
    tenant_id: UUID
    checked_at: AwareDatetime
    checked_count: int = Field(ge=0, le=10_000)
    max_entries: int = Field(ge=1, le=10_000)
    head_sequence: Sequence
    head_hash: Hash
    assurance: Literal["local_chain_only"] = "local_chain_only"
    anchor_status: AnchorStatusView = Field(default_factory=AnchorStatusView)

    @model_validator(mode="after")
    def bounds(self) -> "VerificationView":
        if self.checked_count > self.max_entries:
            raise ValueError("Check exceeded its bound")
        if int(self.head_sequence) > 2**63 - 1:
            raise ValueError("Invalid head sequence")
        return self


class VerifiedAudit(VerificationView):
    status: Literal["verified"] = "verified"
    failure_code: None = None

    @model_validator(mode="after")
    def complete(self) -> "VerifiedAudit":
        if int(self.head_sequence) != self.checked_count:
            raise ValueError("Verification did not reach its head")
        return self


class InvalidAudit(VerificationView):
    status: Literal["invalid"] = "invalid"
    failure_code: Literal["sequence_gap", "hash_mismatch", "head_mismatch"]


class IncompleteAudit(VerificationView):
    status: Literal["incomplete"] = "incomplete"
    failure_code: Literal["verification_limit"] = "verification_limit"

    @model_validator(mode="after")
    def limited(self) -> "IncompleteAudit":
        if int(self.head_sequence) <= self.max_entries:
            raise ValueError("Incomplete check must exceed its bound")
        return self


AuditVerification = Annotated[
    VerifiedAudit | InvalidAudit | IncompleteAudit, Field(discriminator="status")
]
