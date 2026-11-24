"""Typed boundaries for synthetic DNS enrichment (ADR-0047)."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from mediguard_contracts.machine import DnsBatchReceipt as DnsBatchReceipt
from mediguard_contracts.machine import DnsIngestRequest as DnsIngestRequest
from mediguard_contracts.machine import DnsRowOutcome as DnsRowOutcome
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.events.schemas import Cursor, EventQuery, Time
from mediguard_api.inventory.schemas import Address

QType = Literal["A", "AAAA", "CNAME", "PTR", "SRV"]
RCode = Literal["NOERROR", "FORMERR", "SERVFAIL", "NXDOMAIN", "NOTIMP", "REFUSED"]
EvalOutcome = Literal["matched", "not_matched", "not_applicable"]
EvalReason = Literal[
    "identity_unresolved",
    "identity_not_high",
    "baseline_not_active",
    "domain_baseline_not_configured",
    "within_approved_domains",
    "domain_not_approved",
]


class DnsView(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
        frozen=True,
        json_schema_serialization_defaults_required=True,
    )


class DnsObservationSummary(DnsView):
    id: UUID
    sensor_id: UUID
    capture_segment_id: UUID
    observed_at: AwareDatetime
    received_at: AwareDatetime
    time_quality: Literal["normal", "skew_suspected"]
    origin_ip: Address
    responder_ip: Address
    responder_port: int = Field(ge=0, le=65535)
    transport: Literal["tcp", "udp"]
    query: str = Field(max_length=253)
    qtype: QType
    rcode: RCode | None
    answers: tuple[Address, ...] = Field(max_length=8)
    identity_status: Literal["resolved", "unknown", "ambiguous"]
    identity_method: Literal["static_ip", "unresolved"]
    identity_confidence: Literal["high", "medium", "low", "unknown"]
    device_id: UUID | None
    eval_outcome: EvalOutcome
    eval_reason: EvalReason


class DnsObservationDetail(DnsObservationSummary):
    dns_fingerprint_version: Literal[1]
    source_event_id: str = Field(max_length=128)
    stable_record_key: str = Field(max_length=128)
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    mapping_id: UUID | None
    mapping_revision_id: UUID | None
    baseline_revision_id: UUID | None
    baseline_reason: Literal[
        "active",
        "missing",
        "not_yet_effective",
        "retired",
        "expired",
        "inventory_archived",
        "identity_unresolved",
    ]
    rule_id: Literal["DNS-001"]
    rule_version: Literal[1]
    rule_spec_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    evaluated_at: AwareDatetime


class DnsObservationPage(DnsView):
    items: tuple[DnsObservationSummary, ...] = Field(max_length=100)
    next_cursor: Cursor | None


class DnsObservationQuery(RequestContract):
    limit: int = Field(default=50, ge=1, le=100)
    after: Cursor | None = None
    device_id: UUID | None = None
    sensor_id: UUID | None = None
    origin_ip: Address | None = None
    qtype: QType | None = None
    eval_outcome: EvalOutcome | None = None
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
    def interval(self) -> "DnsObservationQuery":
        if self.observed_from and self.observed_until and self.observed_from >= self.observed_until:
            raise ValueError("Time interval must be nonempty")
        return self

    def canonical_filters(self) -> str:
        return self.model_dump_json(exclude={"limit", "after"})


class DnsAlertSummary(DnsView):
    id: UUID
    device_id: UUID
    rule_id: Literal["DNS-001"]
    rule_version: Literal[1]
    spec_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    bucket_at: AwareDatetime
    severity: Literal["low"]
    evidence_confidence: Literal["high"]
    identity_confidence: Literal["high"]
    title: str = Field(max_length=120)
    description: str = Field(max_length=600)
    match_count: int = Field(ge=1)
    first_seen_at: AwareDatetime
    last_seen_at: AwareDatetime
    created_at: AwareDatetime
    updated_at: AwareDatetime


class DnsAlertPage(DnsView):
    items: tuple[DnsAlertSummary, ...] = Field(max_length=100)
    next_cursor: Cursor | None


class ApprovedSnapshot(DnsView):
    baseline_revision_id: UUID
    baseline_version: int
    state: Literal["active", "retired"]
    erased: bool
    approved_domains: tuple[str, ...] = Field(max_length=100)


class DnsEvidence(DnsView):
    observation: DnsObservationSummary
    baseline_revision_id: UUID
    reason: Literal["domain_not_approved"]


class DnsRuleFacts(DnsView):
    rule_id: Literal["DNS-001"]
    version: Literal[1]
    spec_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    predicate: str
    match: str
    normalization: str
    identity_requirement: str


class DnsAlertDetail(DnsView):
    alert: DnsAlertSummary
    rule: DnsRuleFacts
    evidence: tuple[DnsEvidence, ...] = Field(max_length=25)
    evidence_total: int = Field(ge=0)
    snapshots: tuple[ApprovedSnapshot, ...] = Field(max_length=25)
    note: Literal[
        "Investigative signal from synthetic metadata only; this is not confirmed compromise."
    ] = "Investigative signal from synthetic metadata only; this is not confirmed compromise."


class SensorDnsSetting(DnsView):
    sensor_id: UUID
    slug: str
    name: str
    capture_mode: Literal["fixture", "pcap_replay", "live"]
    opted_in: bool
    version: int


class DnsSettings(DnsView):
    enabled: bool
    workspace_version: int = Field(ge=0, le=2**31 - 1)
    sensors: tuple[SensorDnsSetting, ...] = Field(max_length=100)
    boundary: Literal[
        "Synthetic reserved-name fixtures only. Zeek DNS analyzer, SNI and live capture stay gated."
    ] = "Synthetic reserved-name fixtures only. Zeek DNS analyzer, SNI and live capture stay gated."


class DnsSettingsPatch(RequestContract):
    workspace_version: int = Field(strict=True, ge=0, le=2**31 - 1)
    enabled: bool = Field(strict=True)


class DnsSensorPatch(RequestContract):
    version: int = Field(strict=True, ge=1, le=2**31 - 1)
    opted_in: bool = Field(strict=True)
