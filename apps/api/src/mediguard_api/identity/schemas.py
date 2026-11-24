"""Typed boundaries for synthetic passive identity and hardware bindings (ADR-0048)."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from mediguard_contracts.machine import IdentityBatchReceipt as IdentityBatchReceipt
from mediguard_contracts.machine import IdentityIngestRequest as IdentityIngestRequest
from mediguard_contracts.machine import IdentityRowOutcome as IdentityRowOutcome
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.events.schemas import Cursor, EventQuery, Time
from mediguard_api.inventory.schemas import Address, Rationale, Timestamp, Version

ObservationKind = Literal["dhcp_lease", "arp_observation"]
Method = Literal["dhcp_lease", "arp_observation", "unresolved"]
Confidence = Literal["medium", "low", "unknown"]
Outcome = Literal["matched", "not_matched", "not_applicable"]
Reason = Literal[
    "mac_not_bound",
    "static_mapping_overrides",
    "no_prior_observation",
    "same_address_as_prior",
    "bound_mac_new_address",
    "single_mac_claim",
    "address_claimed_by_multiple_macs",
]
MacText = str
MAC_PATTERN = r"^02(:[0-9a-f]{2}){5}$"


class IdentityView(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
        frozen=True,
        json_schema_serialization_defaults_required=True,
    )


class EvaluationSummary(IdentityView):
    id: UUID
    rule_id: Literal["ID-001", "ID-002"]
    rule_version: Literal[1]
    rule_spec_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    eval_outcome: Outcome
    eval_reason: Reason
    device_id: UUID | None
    evaluated_at: AwareDatetime


class IdentityObservationSummary(IdentityView):
    id: UUID
    sensor_id: UUID
    capture_segment_id: UUID
    observed_at: AwareDatetime
    received_at: AwareDatetime
    time_quality: Literal["normal", "skew_suspected"]
    observation_kind: ObservationKind
    mac: str = Field(pattern=MAC_PATTERN)
    ip: Address
    lease_seconds: int | None = Field(ge=60, le=604800)
    identity_method: Method
    identity_confidence: Confidence
    device_id: UUID | None


class IdentityObservationDetail(IdentityObservationSummary):
    identity_fingerprint_version: Literal[1]
    source_event_id: str = Field(max_length=128)
    stable_record_key: str = Field(max_length=128)
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    binding_id: UUID | None
    binding_revision_id: UUID | None
    evaluations: tuple[EvaluationSummary, ...] = Field(max_length=4)


class IdentityObservationPage(IdentityView):
    items: tuple[IdentityObservationSummary, ...] = Field(max_length=100)
    next_cursor: Cursor | None


class IdentityObservationQuery(RequestContract):
    limit: int = Field(default=50, ge=1, le=100)
    after: Cursor | None = None
    device_id: UUID | None = None
    sensor_id: UUID | None = None
    capture_segment_id: UUID | None = None
    ip: Address | None = None
    observation_kind: ObservationKind | None = None
    observed_from: Time | None = None
    observed_until: Time | None = None

    @field_validator("limit", mode="before")
    @classmethod
    def page_limit(cls, value: object) -> object:
        return EventQuery.page_limit(value)

    @field_validator("observed_from", "observed_until")
    @classmethod
    def utc(cls, value: datetime | None) -> datetime | None:
        try:
            return value.astimezone(UTC) if value else None
        except OverflowError:
            raise ValueError("Time is outside the supported range") from None

    @model_validator(mode="after")
    def interval(self) -> "IdentityObservationQuery":
        if self.observed_from and self.observed_until and self.observed_from >= self.observed_until:
            raise ValueError("Time interval must be nonempty")
        return self

    def canonical_filters(self) -> str:
        return self.model_dump_json(exclude={"limit", "after"})


class SensorIdentitySetting(IdentityView):
    sensor_id: UUID
    slug: str
    name: str
    capture_mode: Literal["fixture", "pcap_replay", "live"]
    opted_in: bool
    version: int


Boundary = Literal[
    "Synthetic locally administered MACs from reviewed fixtures only. "
    "Zeek DHCP/ARP analyzers on real traffic and active probing stay gated."
]
BOUNDARY: Boundary = (
    "Synthetic locally administered MACs from reviewed fixtures only. "
    "Zeek DHCP/ARP analyzers on real traffic and active probing stay gated."
)


class IdentitySettings(IdentityView):
    enabled: bool
    workspace_version: int = Field(ge=0, le=2**31 - 1)
    sensors: tuple[SensorIdentitySetting, ...] = Field(max_length=100)
    boundary: Boundary = BOUNDARY


class IdentitySettingsPatch(RequestContract):
    workspace_version: int = Field(strict=True, ge=0, le=2**31 - 1)
    enabled: bool = Field(strict=True)


class IdentitySensorPatch(RequestContract):
    version: int = Field(strict=True, ge=1, le=2**31 - 1)
    opted_in: bool = Field(strict=True)


class BindingFields(RequestContract):
    effective_from: Timestamp | None = None
    effective_until: Timestamp | None = None
    rationale: Rationale

    @model_validator(mode="after")
    def interval(self) -> "BindingFields":
        if (
            self.effective_until is not None
            and self.effective_from is not None
            and self.effective_until <= self.effective_from
        ):
            raise ValueError("Effective end must follow its start")
        return self


class BindingCreate(BindingFields):
    device_id: UUID
    capture_segment_id: UUID
    mac: str = Field(min_length=17, max_length=17)

    @field_validator("mac", mode="before")
    @classmethod
    def synthetic_mac(cls, value: object) -> str:
        from mediguard_contracts.identity import normalize_mac

        if not isinstance(value, str):
            raise ValueError("MAC address must be a string")
        return normalize_mac(value)


class BindingPublish(BindingFields):
    version: Version
    state: Literal["active", "retired"]


class BindingView(IdentityView):
    id: UUID
    tenant_id: UUID
    device_id: UUID
    capture_segment_id: UUID
    mac: str = Field(pattern=MAC_PATTERN)
    version: int
    created_at: AwareDatetime


class BindingRevisionView(IdentityView):
    id: UUID
    tenant_id: UUID
    binding_id: UUID
    version: int
    state: Literal["active", "retired"]
    effective_from: AwareDatetime
    effective_until: AwareDatetime | None
    rationale: str
    actor_user_id: UUID
    recorded_at: AwareDatetime


class BindingPage(IdentityView):
    items: tuple[BindingView, ...] = Field(max_length=100)
    next_cursor: UUID | None


class BindingRevisionPage(IdentityView):
    items: tuple[BindingRevisionView, ...] = Field(max_length=100)
    next_version: int | None


class ResolutionQuery(RequestContract):
    capture_segment_id: UUID
    address: Address
    at: Time


class ResolutionView(IdentityView):
    """Identity precedence outcome at one instant; ambiguity is reported, never guessed."""

    status: Literal["resolved", "unknown", "ambiguous"]
    identity_method: Literal["static_ip", "dhcp_lease", "arp_observation", "unresolved"]
    identity_confidence: Literal["high", "medium", "low", "unknown"]
    device_id: UUID | None
    conflicting_mac_count: int = Field(ge=0, le=500)
