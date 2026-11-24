"""Closed approval and single-source intent contracts; no caller authority or clocks."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.events.schemas import CounterText, EventQuery
from mediguard_api.inventory.schemas import Rationale
from mediguard_api.workspace.schemas import no_controls

RetentionDays = Annotated[int, Field(strict=True, ge=1, le=3650)]
POLICY_DURATIONS = (
    "completed_source_days",
    "expired_session_days",
    "revoked_credential_days",
    "heartbeat_diagnostics_days",
    "closed_investigation_days",
    "positive_evidence_days",
    "configuration_revision_days",
    "archived_device_days",
    "completed_source_identity_days",
    "dns_observation_days",
    "passive_identity_days",
    "external_import_days",
)


class RetentionPolicyPatch(RequestContract):
    version: int = Field(strict=True, ge=0, le=2**31 - 1)
    completed_source_days: RetentionDays | None = None
    expired_session_days: RetentionDays | None = None
    revoked_credential_days: RetentionDays | None = None
    heartbeat_diagnostics_days: RetentionDays | None = None
    closed_investigation_days: RetentionDays | None = None
    positive_evidence_days: RetentionDays | None = None
    configuration_revision_days: RetentionDays | None = None
    archived_device_days: RetentionDays | None = None
    completed_source_identity_days: RetentionDays | None = None
    dns_observation_days: RetentionDays | None = None
    passive_identity_days: RetentionDays | None = None
    external_import_days: RetentionDays | None = None
    rationale: Annotated[Rationale, AfterValidator(no_controls)]

    @model_validator(mode="after")
    def has_change(self) -> "RetentionPolicyPatch":
        if not self.model_fields_set.intersection(POLICY_DURATIONS):
            raise ValueError("At least one retention duration is required")
        return self


class RetentionRunRequest(RequestContract):
    operation_id: UUID
    policy_version: int = Field(strict=True, ge=1, le=2**31 - 1)
    source_session_id: UUID


class RetentionRetry(RequestContract):
    expected_version: str = Field(strict=True, max_length=19, pattern=r"^[1-9][0-9]{0,18}$")

    @field_validator("expected_version")
    @classmethod
    def valid_version(cls, value: str) -> str:
        if int(value) > 2**63 - 1:
            raise ValueError("Run version is out of range")
        return value


class RetentionView(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, json_schema_serialization_defaults_required=True
    )


class RetentionPolicyView(RetentionView):
    tenant_id: UUID
    version: int = Field(ge=0, le=2**31 - 1)
    completed_source_days: RetentionDays | None
    expired_session_days: RetentionDays | None
    revoked_credential_days: RetentionDays | None
    heartbeat_diagnostics_days: RetentionDays | None
    closed_investigation_days: RetentionDays | None
    positive_evidence_days: RetentionDays | None
    configuration_revision_days: RetentionDays | None
    archived_device_days: RetentionDays | None
    completed_source_identity_days: RetentionDays | None
    dns_observation_days: RetentionDays | None
    passive_identity_days: RetentionDays | None
    external_import_days: RetentionDays | None
    approved_at: AwareDatetime | None
    approved_by: UUID | None
    rationale: str | None = Field(max_length=500)


class RetentionCandidateQuery(RequestContract):
    limit: int = Field(default=25, ge=1, le=100)
    after: UUID | None = None

    @field_validator("limit", mode="before")
    @classmethod
    def page_limit(cls, value: object) -> object:
        return EventQuery.page_limit(value)


class RetentionCandidate(RetentionView):
    source_session_id: UUID
    fixture_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    completed_at: AwareDatetime | None
    run_id: UUID | None


class RetentionCandidatePage(RetentionView):
    tenant_id: UUID
    items: tuple[RetentionCandidate, ...] = Field(max_length=100)
    next_after: UUID | None


POSITIVE_REVIEW_LIMIT = 10_000
PositiveReviewCount = Annotated[int, Field(ge=0, le=POSITIVE_REVIEW_LIMIT)]


PositiveTimingStatus = Literal[
    "no_positive_evidence",
    "policy_disabled",
    "held",
    "investigation_pending",
    "source_work_incomplete",
    "age_not_reached",
    "age_reached",
]


class PositiveEvidenceTiming(RetentionView):
    status: PositiveTimingStatus
    policy_version: int = Field(ge=0, le=2**31 - 1)
    retention_days: RetentionDays | None
    age_basis_at: AwareDatetime | None
    eligible_at: AwareDatetime | None
    component_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None


class PositiveEvidenceReview(RetentionView):
    tenant_id: UUID
    source_session_id: UUID
    source_count: PositiveReviewCount
    alert_count: PositiveReviewCount
    network_investigation_count: PositiveReviewCount
    unretired_network_count: PositiveReviewCount
    attached_manual_count: PositiveReviewCount
    held_network_count: PositiveReviewCount
    held_manual_count: PositiveReviewCount
    unfinalized_source_count: PositiveReviewCount
    timing: PositiveEvidenceTiming


class PositiveEvidenceApproval(RequestContract):
    confirm_expiry: Literal[True]
    operation_id: UUID
    policy_version: int = Field(strict=True, ge=1, le=2**31 - 1)
    component_sha256: Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]

    @field_validator("confirm_expiry", mode="before")
    @classmethod
    def explicit_approval(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Positive evidence expiry requires explicit confirmation")
        return value


class PositiveEvidenceApprovalReceipt(RetentionView):
    model_config = ConfigDict(from_attributes=True)

    tenant_id: UUID
    id: UUID
    review_source_id: UUID
    policy_version: int = Field(ge=1, le=2**31 - 1)
    retention_days: RetentionDays
    approved_by: UUID
    component_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    age_basis_at: AwareDatetime
    eligible_at: AwareDatetime
    approved_at: AwareDatetime
    source_count: PositiveReviewCount
    case_count: PositiveReviewCount
    alert_count: PositiveReviewCount


SignalFamily = Literal["dns", "identity"]


class SignalEvidenceReview(RetentionView):
    """Eligibility for one signal incident and every alert and observation behind it."""

    tenant_id: UUID
    signal_incident_id: UUID
    family: SignalFamily
    alert_count: PositiveReviewCount
    observation_count: PositiveReviewCount
    unretired_count: PositiveReviewCount
    attached_manual_count: PositiveReviewCount
    held_signal_count: PositiveReviewCount
    held_manual_count: PositiveReviewCount
    timing: PositiveEvidenceTiming


class SignalEvidenceApprovalReceipt(RetentionView):
    model_config = ConfigDict(from_attributes=True)

    tenant_id: UUID
    id: UUID
    review_incident_id: UUID
    review_family: SignalFamily
    policy_version: int = Field(ge=1, le=2**31 - 1)
    retention_days: RetentionDays
    approved_by: UUID
    component_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    age_basis_at: AwareDatetime
    eligible_at: AwareDatetime
    approved_at: AwareDatetime
    case_count: PositiveReviewCount
    alert_count: PositiveReviewCount
    observation_count: PositiveReviewCount


EligibilityReason = Literal[
    "eligible",
    "disabled",
    "source_incomplete",
    "work_incomplete",
    "evidence_pinned",
    "already_expired",
    "too_recent",
]


class RetentionEligibilityView(RetentionView):
    tenant_id: UUID
    source_session_id: UUID
    policy_version: int = Field(ge=0, le=2**31 - 1)
    reason: EligibilityReason
    positive_expiry_id: UUID | None
    completion_id: UUID | None
    source_ready_at: AwareDatetime | None
    eligible_after: AwareDatetime | None


class RetentionCounts(RetentionView):
    anchors_removed: CounterText
    evaluations_removed: CounterText
    tasks_removed: CounterText
    results_removed: CounterText
    admissions_removed: CounterText
    candidates_removed: CounterText
    jobs_removed: CounterText
    batches_removed: CounterText
    events_removed: CounterText


class RetentionRunView(RetentionView):
    tenant_id: UUID
    id: UUID
    source_session_id: UUID
    completion_id: UUID
    version: str = Field(max_length=19, pattern=r"^[1-9][0-9]{0,18}$")
    policy_version: int = Field(ge=1, le=2**31 - 1)
    retention_days: RetentionDays
    approved_by: UUID
    fenced_at: AwareDatetime
    source_ready_at: AwareDatetime
    eligible_after: AwareDatetime
    finished_at: AwareDatetime | None
    available_at: AwareDatetime
    state: Literal["pending", "leased", "done", "failed"]
    phase: int = Field(ge=0, le=9)
    attempts: int = Field(ge=0, le=10)
    error_code: Literal["evaluation_failed", "lease_attempts_exhausted"] | None
    counts: RetentionCounts


class SessionRetentionRequest(RequestContract):
    operation_id: UUID
    policy_version: int = Field(strict=True, ge=1, le=2**31 - 1)


class SessionRetentionPreview(RetentionView):
    tenant_id: UUID
    policy_version: int = Field(ge=0, le=2**31 - 1)
    cutoff_at: AwareDatetime | None
    eligible_in_next_batch: int = Field(ge=0, le=100)
    more_eligible: bool


class SessionRetentionRunView(RetentionView):
    tenant_id: UUID
    id: UUID
    policy_version: int = Field(ge=1, le=2**31 - 1)
    retention_days: RetentionDays
    approved_by: UUID
    executed_at: AwareDatetime
    cutoff_at: AwareDatetime
    sessions_removed: int = Field(ge=0, le=100)


class CredentialRetentionRunView(RetentionView):
    tenant_id: UUID
    id: UUID
    policy_version: int = Field(ge=1, le=2**31 - 1)
    retention_days: RetentionDays
    approved_by: UUID
    executed_at: AwareDatetime
    cutoff_at: AwareDatetime
    proofs_erased: int = Field(ge=0, le=100)


class HeartbeatRetentionRunView(RetentionView):
    tenant_id: UUID
    id: UUID
    policy_version: int = Field(ge=1, le=2**31 - 1)
    retention_days: RetentionDays
    approved_by: UUID
    executed_at: AwareDatetime
    cutoff_at: AwareDatetime
    diagnostics_erased: int = Field(ge=0, le=100)


class ObservationRetentionRunView(RetentionView):
    """Receipt for one approved removal of non-positive DNS or passive-identity observations."""

    tenant_id: UUID
    id: UUID
    policy_version: int = Field(ge=1, le=2**31 - 1)
    retention_days: RetentionDays
    approved_by: UUID
    executed_at: AwareDatetime
    cutoff_at: AwareDatetime
    observations_erased: int = Field(ge=0, le=100)
