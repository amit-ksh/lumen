from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.baselines.schemas import ConnectionByteLimit
from mediguard_api.events.schemas import CounterText, Cursor, EventDetail, EventQuery, Time
from mediguard_api.inventory.schemas import Address
from mediguard_api.investigations.registry import IncidentKind

Kind = Literal["network", "sensor", "signal"]
Rule = Literal["NET-001", "NET-002", "NET-003", "NET-004", "SYS-001", "DNS-001", "ID-001", "ID-002"]
Status = Literal["open", "under_review", "resolved"]


class PageQuery(RequestContract):
    limit: int = Field(default=50, ge=1, le=100)
    after: Cursor | None = None

    @field_validator("limit", mode="before")
    @classmethod
    def page_limit(cls, value: object) -> object:
        return EventQuery.page_limit(value)


class TypeQuery(RequestContract):
    kind: Kind


class TypedPageQuery(PageQuery):
    kind: Kind


class SearchFilters(RequestContract):
    kind: IncidentKind | None = None
    rule_id: Rule | None = None
    severity: Literal["low", "medium"] | None = None
    device_id: UUID | None = None
    sensor_id: UUID | None = None
    created_from: Time | None = None
    created_until: Time | None = None

    @field_validator("created_from", "created_until")
    @classmethod
    def utc(cls, value: datetime | None) -> datetime | None:
        return EventQuery.utc(value)

    @model_validator(mode="after")
    def interval(self) -> "SearchFilters":
        if self.created_from and self.created_until and self.created_from >= self.created_until:
            raise ValueError("Time interval must be nonempty")
        return self


class SearchQuery(SearchFilters, PageQuery):
    pass


class AlertFilters(SearchFilters):
    kind: Kind | None = None


class IncidentFilters(SearchFilters):
    status: Status | None = None


class InvestigationQuery(AlertFilters, PageQuery):
    pass


class IncidentQuery(IncidentFilters, PageQuery):
    pass


class View(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        from_attributes=True,
        json_schema_serialization_defaults_required=True,
    )


class SensorEpisodeView(View):
    id: UUID
    sensor_id: UUID
    capture_segment_id: UUID
    capture_mode: Literal["fixture", "pcap_replay", "live"]
    enrolled_at: AwareDatetime
    basis_heartbeat_id: UUID | None
    basis_sequence: CounterText
    basis_at: AwareDatetime
    reason: Literal["never_seen_overdue", "heartbeat_overdue"]
    started_at: AwareDatetime
    detected_at: AwareDatetime
    recovery_heartbeat_id: UUID | None
    recovery_sequence: CounterText | None
    recovery_at: AwareDatetime | None
    threshold_seconds: Literal[180] = 180
    strictly_greater: Literal[True] = True

    @field_validator("basis_sequence", "recovery_sequence", mode="before")
    @classmethod
    def sequence(cls, value: object) -> object:
        if type(value) is int and 0 <= value <= 2**63 - 1:
            return str(value)
        if value is None or (
            isinstance(value, str)
            and len(value) <= 19
            and value.isascii()
            and value.isdecimal()
            and int(value) < 2**63
        ):
            return value
        raise ValueError("Invalid receipt sequence")


class AlertBase(View):
    kind: Kind
    id: UUID
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=600)
    rule_version: Literal[1]
    spec_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    evidence_confidence: Literal["high"]
    created_at: AwareDatetime
    updated_at: AwareDatetime


class NetworkAlertView(AlertBase):
    kind: Literal["network"] = "network"
    rule_id: Literal["NET-001", "NET-002", "NET-003", "NET-004"]
    severity: Literal["medium"]
    identity_confidence: Literal["high"]
    time_basis: Literal["source_event_time"] = "source_event_time"
    device_id: UUID
    responder_ip: Address
    responder_port: int = Field(ge=0, le=65535)
    transport: Literal["tcp", "udp", "icmp", "unknown"]
    bucket_at: AwareDatetime
    match_count: int = Field(ge=1, le=2**31 - 1)
    first_seen_at: AwareDatetime
    last_seen_at: AwareDatetime


class SensorAlertView(AlertBase):
    kind: Literal["sensor"] = "sensor"
    rule_id: Literal["SYS-001"] = "SYS-001"
    rule_version: Literal[1] = 1
    severity: Literal["low"]
    identity_confidence: Literal["unknown"]
    time_basis: Literal["server_time"]
    episode: SensorEpisodeView


class SignalAlertView(View):
    """Generic signal alert (ADR-0060). Severity and both confidences are separate fields."""

    kind: Literal["signal"] = "signal"
    id: UUID
    family: Literal["dns", "identity"]
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=600)
    rule_id: Literal["DNS-001", "ID-001", "ID-002"]
    rule_version: Literal[1]
    spec_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    severity: Literal["low", "medium"]
    evidence_confidence: Literal["high", "medium"]
    identity_confidence: Literal["high", "medium", "low", "unknown"]
    time_basis: Literal["source_event_time"] = "source_event_time"
    subject_kind: Literal["device", "segment_address"]
    device_id: UUID | None
    capture_segment_id: UUID | None
    subject_ip: Address | None
    bucket_at: AwareDatetime
    match_count: int = Field(ge=1, le=2**31 - 1)
    first_seen_at: AwareDatetime
    last_seen_at: AwareDatetime
    created_at: AwareDatetime
    updated_at: AwareDatetime


AlertView = Annotated[
    NetworkAlertView | SensorAlertView | SignalAlertView, Field(discriminator="kind")
]


class AlertPage(View):
    items: tuple[AlertView, ...] = Field(max_length=100)
    next_cursor: Cursor | None


class IncidentBase(View):
    kind: Kind
    id: UUID
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=600)
    status: Status
    version: int = Field(ge=1, le=2**31 - 1)
    assigned_user_id: UUID | None
    resolved_at: AwareDatetime | None
    resolution_reason: str | None = Field(min_length=10, max_length=500)
    first_seen_at: AwareDatetime
    last_seen_at: AwareDatetime
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def disposition(self) -> "IncidentBase":
        resolved = self.resolved_at is not None and self.resolution_reason is not None
        empty = self.resolved_at is None and self.resolution_reason is None
        if not (resolved if self.status == "resolved" else empty):
            raise ValueError("Invalid human disposition")
        return self


class NetworkIncidentView(IncidentBase):
    kind: Literal["network"] = "network"
    time_basis: Literal["source_event_time"] = "source_event_time"
    severity_max: Literal["medium"]
    device_id: UUID
    responder_ip: Address
    responder_port: int = Field(ge=0, le=65535)
    transport: Literal["tcp", "udp", "icmp", "unknown"]
    bucket_at: AwareDatetime
    alert_count: int = Field(ge=1, le=2**31 - 1)


class SensorIncidentView(IncidentBase):
    kind: Literal["sensor"] = "sensor"
    time_basis: Literal["server_time"] = "server_time"
    severity_max: Literal["low"]
    alert_count: Literal[1] = 1
    alert_id: UUID
    episode: SensorEpisodeView


class SignalIncidentView(IncidentBase):
    kind: Literal["signal"] = "signal"
    family: Literal["dns", "identity"]
    time_basis: Literal["source_event_time"] = "source_event_time"
    severity_max: Literal["low", "medium"]
    subject_kind: Literal["device", "segment_address"]
    device_id: UUID | None
    capture_segment_id: UUID | None
    subject_ip: Address | None
    bucket_at: AwareDatetime
    alert_count: int = Field(ge=1, le=2**31 - 1)


class ManualIncidentView(View):
    id: UUID
    kind: Literal["manual"] = "manual"
    title: str = Field(min_length=3, max_length=120)
    summary: str = Field(min_length=10, max_length=600)
    status: Status
    version: int = Field(ge=1, le=2**31 - 1)
    assigned_user_id: UUID | None
    resolved_at: AwareDatetime | None
    resolution_reason: str | None = Field(min_length=10, max_length=500)
    severity_max: Literal["low", "medium"] | None
    alert_count: int = Field(ge=0, le=1000)
    time_basis: Literal["human_record_time"] = "human_record_time"
    created_at: AwareDatetime
    updated_at: AwareDatetime


IncidentView = Annotated[
    NetworkIncidentView | SensorIncidentView | ManualIncidentView | SignalIncidentView,
    Field(discriminator="kind"),
]


class IncidentPage(View):
    items: tuple[IncidentView, ...] = Field(max_length=100)
    next_cursor: Cursor | None


class EvidenceFact(View):
    """Approved investigation facts; deliberately excludes full event-detail fields."""

    id: UUID
    observed_at: AwareDatetime
    received_at: AwareDatetime
    snapshot_at: AwareDatetime
    source_session_id: UUID
    sensor_id: UUID
    capture_segment_id: UUID
    source_type: Literal["fixture"]
    clock_basis: Literal["registered_fixture"]
    fixture_id: str = Field(min_length=1, max_length=128)
    time_quality: Literal["normal", "skew_suspected"]
    origin_ip: Address
    responder_ip: Address
    responder_port: int = Field(ge=0, le=65535)
    transport: Literal["tcp", "udp", "icmp", "unknown"]
    connection_state: str | None = Field(max_length=8)
    identity_status: Literal["resolved"]
    identity_method: Literal["static_ip"]
    identity_confidence: Literal["high"]
    device_id: UUID
    mapping_id: UUID
    mapping_revision_id: UUID
    baseline_id: UUID | None
    baseline_revision_id: UUID | None
    baseline_reason: Literal[
        "identity_unresolved", "missing", "active", "expired", "retired", "not_yet_effective"
    ]


class ConnectionVolume(View):
    origin_bytes: CounterText
    response_bytes: CounterText
    connection_byte_limit: ConnectionByteLimit

    @field_validator("origin_bytes", "response_bytes", "connection_byte_limit", mode="before")
    @classmethod
    def exact_counter(cls, value: object) -> str | None:
        return EventDetail.exact_counter(value)


class NetworkEvidence(View):
    kind: Literal["network"] = "network"
    evaluation_id: UUID
    reason: Literal[
        "peer_not_approved",
        "port_transport_not_approved",
        "failure_threshold",
        "connection_byte_limit_exceeded",
    ]
    event: EvidenceFact
    volume: ConnectionVolume | None = None


class SensorEvidence(View):
    kind: Literal["sensor"] = "sensor"
    episode: SensorEpisodeView


class DnsEvidence(View):
    """One matched synthetic DNS observation. Names are withheld from viewers (ADR-0060)."""

    kind: Literal["dns_observation"] = "dns_observation"
    observation_id: UUID
    reason: Literal["domain_not_approved"]
    names_withheld: bool
    observed_at: AwareDatetime
    received_at: AwareDatetime
    time_quality: Literal["normal", "skew_suspected"]
    sensor_id: UUID
    capture_segment_id: UUID
    origin_ip: Address
    responder_ip: Address
    responder_port: int = Field(ge=0, le=65535)
    transport: Literal["tcp", "udp"]
    qtype: Literal["A", "AAAA", "CNAME", "PTR", "SRV"]
    rcode: Literal["NOERROR", "FORMERR", "SERVFAIL", "NXDOMAIN", "NOTIMP", "REFUSED"] | None
    identity_method: Literal["static_ip"]
    identity_confidence: Literal["high"]
    device_id: UUID
    mapping_id: UUID
    mapping_revision_id: UUID
    baseline_revision_id: UUID
    baseline_version: int = Field(ge=1, le=2**31 - 1)
    baseline_state: Literal["active", "retired"]
    baseline_erased: bool
    query: str | None = Field(max_length=253)
    answers: tuple[Address, ...] | None = Field(max_length=8)
    approved_domains: tuple[str, ...] | None = Field(max_length=100)

    @model_validator(mode="after")
    def redaction(self) -> "DnsEvidence":
        values = (self.query, self.answers, self.approved_domains)
        if self.names_withheld != all(item is None for item in values):
            raise ValueError("Names are withheld exactly when no name is present")
        return self


class IdentityWitness(View):
    """One observation behind an identity decision, frozen at evaluation time (ADR-0048)."""

    observation_id: UUID
    observation_kind: Literal["dhcp_lease", "arp_observation"]
    observed_at: AwareDatetime
    mac: str | None = Field(pattern=r"^02(:[0-9a-f]{2}){5}$")


class IdentityEvidence(View):
    """One matched ID-001/ID-002 decision. MACs are withheld from viewers (ADR-0048)."""

    kind: Literal["identity_evaluation"] = "identity_evaluation"
    evaluation_id: UUID
    observation_id: UUID
    rule_id: Literal["ID-001", "ID-002"]
    reason: Literal["bound_mac_new_address", "address_claimed_by_multiple_macs"]
    macs_withheld: bool
    observed_at: AwareDatetime
    received_at: AwareDatetime
    time_quality: Literal["normal", "skew_suspected"]
    sensor_id: UUID
    capture_segment_id: UUID
    observation_kind: Literal["dhcp_lease", "arp_observation"]
    address: Address
    lease_seconds: int | None = Field(ge=60, le=604800)
    identity_method: Literal["dhcp_lease", "arp_observation", "unresolved"]
    identity_confidence: Literal["medium", "low", "unknown"]
    device_id: UUID | None
    binding_revision_id: UUID | None
    prior_address: Address | None
    window_seconds: Literal[60] | None
    mac: str | None = Field(pattern=r"^02(:[0-9a-f]{2}){5}$")
    witnesses: tuple[IdentityWitness, ...] = Field(max_length=10)

    @model_validator(mode="after")
    def redaction(self) -> "IdentityEvidence":
        values = (self.mac, *(item.mac for item in self.witnesses))
        if self.macs_withheld != all(item is None for item in values):
            raise ValueError("MACs are withheld exactly when no MAC is present")
        return self


class EvidencePage(View):
    items: tuple[
        Annotated[
            NetworkEvidence | SensorEvidence | DnsEvidence | IdentityEvidence,
            Field(discriminator="kind"),
        ],
        ...,
    ] = Field(max_length=100)
    next_cursor: Cursor | None
    total_matches: int = Field(ge=1, le=2**31 - 1)


class FailureSnapshotView(View):
    id: UUID
    evaluation_id: UUID
    source_session_id: UUID
    device_id: UUID
    qualifying_count: int = Field(ge=5, le=10000)
    recorded_at: AwareDatetime
    threshold: Literal[5] = 5
    window_seconds: Literal[60] = 60
    anchor: EvidenceFact
    witnesses: tuple[EvidenceFact, ...] = Field(min_length=5, max_length=5)


class FailureSnapshotPage(View):
    applicable: bool
    items: tuple[FailureSnapshotView, ...] = Field(max_length=100)
    next_cursor: Cursor | None
