import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.inventory.schemas import Address

ISO_PATTERN = (
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})$"
)


def iso(value: object) -> object:
    if isinstance(value, str) and (len(value) > 32 or not re.fullmatch(ISO_PATTERN, value)):
        raise ValueError("Use an ISO timestamp")
    if not isinstance(value, (str, datetime)):
        raise ValueError("Use an ISO timestamp")
    return value


Time = Annotated[
    AwareDatetime,
    BeforeValidator(iso),
    Field(json_schema_extra={"pattern": ISO_PATTERN, "minLength": 20, "maxLength": 32}),
]
Cursor = Annotated[
    str, Field(min_length=1, max_length=2048, pattern=r"^[A-Za-z0-9_-]+\.[a-f0-9]{64}$")
]
CounterText = Annotated[str, Field(max_length=19, pattern=r"^(?:0|[1-9][0-9]{0,18})$")]
DecimalText = Annotated[str, Field(max_length=242, pattern=r"^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")]


def port_input(value: object) -> object:
    if isinstance(value, str):
        if not value.isascii() or not value.isdecimal() or not 1 <= len(value) <= 5:
            raise ValueError("Use a bounded decimal port")
        return int(value)
    if type(value) is not int:
        raise ValueError("Use an integer port")
    return value


Port = Annotated[int, Field(ge=0, le=65535), BeforeValidator(port_input)]


class EventFilters(RequestContract):
    device_id: UUID | None = None
    sensor_id: UUID | None = None
    capture_segment_id: UUID | None = None
    source_session_id: UUID | None = None
    origin_ip: Address | None = None
    responder_ip: Address | None = None
    transport: Literal["tcp", "udp", "icmp", "unknown"] | None = None
    identity_status: Literal["resolved", "unknown", "ambiguous"] | None = None
    time_quality: Literal["normal", "skew_suspected"] | None = None
    observed_from: Time | None = None
    observed_until: Time | None = None
    origin_port: Port | None = None
    responder_port: Port | None = None

    @field_validator("observed_from", "observed_until")
    @classmethod
    def utc(cls, value: datetime | None) -> datetime | None:
        try:
            return value.astimezone(UTC) if value else None
        except OverflowError:
            raise ValueError("Time is outside the supported range") from None

    @model_validator(mode="after")
    def interval(self) -> "EventFilters":
        if self.observed_from and self.observed_until and self.observed_from >= self.observed_until:
            raise ValueError("Time interval must be nonempty")
        return self


class EventQuery(EventFilters):
    limit: int = Field(default=50, ge=1, le=100)
    after: Cursor | None = None

    def canonical_filters(self) -> str:
        # Preserve the exact previous events-v1 context when new ports are absent.
        excluded = {"limit", "after"} | {
            name for name in ("origin_port", "responder_port") if getattr(self, name) is None
        }
        return self.model_dump_json(exclude=excluded)

    @field_validator("limit", mode="before")
    @classmethod
    def page_limit(cls, value: object) -> object:
        if isinstance(value, str):
            if not value.isascii() or not value.isdecimal() or len(value) > 3:
                raise ValueError("Invalid page limit")
            return int(value)
        if type(value) is not int:
            raise ValueError("Invalid page limit")
        return value


class EventSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid", frozen=True)
    id: UUID
    observed_at: AwareDatetime
    received_at: AwareDatetime
    snapshot_at: AwareDatetime
    source_type: Literal["fixture"]
    clock_basis: Literal["registered_fixture"]
    fixture_id: str = Field(min_length=1, max_length=128)
    sensor_id: UUID
    capture_segment_id: UUID
    source_session_id: UUID
    origin_ip: Address
    responder_ip: Address
    origin_port: int = Field(ge=0, le=65535)
    responder_port: int = Field(ge=0, le=65535)
    transport: Literal["tcp", "udp", "icmp", "unknown"]
    connection_state: str | None = Field(max_length=8)
    time_quality: Literal["normal", "skew_suspected"]
    identity_status: Literal["resolved", "unknown", "ambiguous"]
    identity_method: Literal["static_ip", "unresolved"]
    identity_confidence: Literal["high", "medium", "low", "unknown"]
    device_id: UUID | None
    baseline_reason: Literal[
        "identity_unresolved", "missing", "active", "expired", "retired", "not_yet_effective"
    ]


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    mapping_id: UUID
    mapping_revision_id: UUID
    device_id: UUID


class ObservedName(BaseModel):
    """A synthetic DNS name this client resolved to the responder shortly before the connection.

    Correlation by tenant, segment, origin, answer IP and a bounded window only. It is context,
    not a claim about process, application or intent.
    """

    model_config = ConfigDict(from_attributes=True, extra="forbid", frozen=True)
    observation_id: UUID
    query: str = Field(max_length=253)
    qtype: Literal["A", "AAAA", "CNAME", "PTR", "SRV"]
    observed_at: AwareDatetime


class EventDetail(EventSummary):
    schema_version: Literal[1]
    fingerprint_version: Literal[1]
    source_event_id: str = Field(min_length=1, max_length=128)
    stable_record_key: str = Field(min_length=1, max_length=128)
    event_fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    mapping_id: UUID | None
    mapping_revision_id: UUID | None
    baseline_id: UUID | None
    baseline_revision_id: UUID | None
    candidate_count_lower_bound: int = Field(ge=0, le=101)
    candidates_truncated: bool
    candidates: tuple[Candidate, ...] = Field(max_length=100)
    observed_names: tuple[ObservedName, ...] = Field(max_length=10)
    service: None
    duration_ms: DecimalText | None
    origin_bytes: CounterText | None
    response_bytes: CounterText | None
    origin_packets: CounterText | None
    response_packets: CounterText | None
    origin_ip_bytes: CounterText | None
    response_ip_bytes: CounterText | None
    missed_bytes: CounterText | None
    history: str | None = Field(max_length=128)
    local_orig: bool | None
    local_resp: bool | None
    ip_proto: int | None = Field(ge=0, le=255)

    @field_validator(
        "origin_bytes",
        "response_bytes",
        "origin_packets",
        "response_packets",
        "origin_ip_bytes",
        "response_ip_bytes",
        "missed_bytes",
        mode="before",
    )
    @classmethod
    def exact_counter(cls, value: object) -> str | None:
        if value is None:
            return None
        if isinstance(value, str) and re.fullmatch(r"0|[1-9][0-9]{0,18}", value):
            value = int(value)
        if type(value) is not int or not 0 <= value <= 2**63 - 1:
            raise ValueError("Counter evidence is invalid")
        return str(value)

    @field_validator("duration_ms", mode="before")
    @classmethod
    def exact_decimal(cls, value: object) -> str | None:
        if value is None:
            return None
        if (
            isinstance(value, str)
            and len(value) <= 242
            and re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", value)
        ):
            value = Decimal(value)
        if (
            not isinstance(value, Decimal)
            or not value.is_finite()
            or len(value.as_tuple().digits) > 120
            or abs(int(value.as_tuple().exponent)) > 120
            or not 0 <= value <= 31_536_000_000
        ):
            raise ValueError("Duration evidence is invalid")
        if value == 0:
            return "0"
        text = format(value, "f")
        return text.rstrip("0").rstrip(".") if "." in text else text


class EventPage(BaseModel):
    items: tuple[EventSummary, ...] = Field(max_length=100)
    next_cursor: Cursor | None
