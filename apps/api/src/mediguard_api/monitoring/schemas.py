import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BeforeValidator, Field, field_validator, model_validator

from mediguard_api.events.schemas import CounterText, EventQuery, Time
from mediguard_api.inventory.schemas import Address
from mediguard_api.investigations.schemas import PageQuery, View
from mediguard_api.pagination import CursorPosition

Transport = Literal["tcp", "udp", "icmp", "unknown"]


def count_text(value: object) -> str:
    if type(value) is int and 0 <= value <= 2**63 - 1:
        return str(value)
    if (
        isinstance(value, str)
        and re.fullmatch(r"0|[1-9][0-9]{0,18}", value)
        and int(value) <= 2**63 - 1
    ):
        return value
    raise ValueError("Invalid retained-record count")


Count = Annotated[CounterText, BeforeValidator(count_text)]


def partition(total: str, *parts: str) -> bool:
    return int(total) == sum(int(part) for part in parts)


class InventoryTotals(View):
    registered: Count
    active: Count
    archived: Count

    @model_validator(mode="after")
    def counts(self) -> "InventoryTotals":
        if not partition(self.registered, self.active, self.archived):
            raise ValueError("Inconsistent inventory partition")
        return self


class SensorTotals(View):
    registered: Count
    recent_contact: Count
    stale_contact: Count
    unknown_contact: Count
    clock_uncertain: Count
    latest_received_at: AwareDatetime | None

    @model_validator(mode="after")
    def counts(self) -> "SensorTotals":
        if not partition(
            self.registered, self.recent_contact, self.stale_contact, self.unknown_contact
        ) or int(self.clock_uncertain) > int(self.unknown_contact):
            raise ValueError("Inconsistent contact partition")
        return self


class AlertTotals(View):
    total: Count
    network: Count
    sensor: Count
    signal: Count
    low: Count
    medium: Count
    latest_created_at: AwareDatetime | None

    @model_validator(mode="after")
    def counts(self) -> "AlertTotals":
        if not partition(self.total, self.network, self.sensor, self.signal) or not partition(
            self.total, self.low, self.medium
        ):
            raise ValueError("Inconsistent alert partition")
        return self


class IncidentTotals(View):
    total: Count
    network: Count
    sensor: Count
    manual: Count
    signal: Count
    open: Count
    under_review: Count
    resolved: Count
    unassigned: Count
    latest_created_at: AwareDatetime | None

    @model_validator(mode="after")
    def counts(self) -> "IncidentTotals":
        if (
            not partition(self.total, self.network, self.sensor, self.manual, self.signal)
            or not partition(self.total, self.open, self.under_review, self.resolved)
            or int(self.unassigned) > int(self.total)
        ):
            raise ValueError("Inconsistent human-status partition")
        return self


class EventTotals(View):
    retained: Count
    resolved_identity: Count
    unknown_identity: Count
    ambiguous_identity: Count
    skew_suspected: Count
    latest_observed_at: AwareDatetime | None
    latest_received_at: AwareDatetime | None

    @model_validator(mode="after")
    def counts(self) -> "EventTotals":
        if not partition(
            self.retained, self.resolved_identity, self.unknown_identity, self.ambiguous_identity
        ) or int(self.skew_suspected) > int(self.retained):
            raise ValueError("Inconsistent retained-event partition")
        return self


class MonitoringSummary(View):
    scope: Literal["retained_synthetic_metadata"] = "retained_synthetic_metadata"
    coverage_status: Literal["unverified"] = "unverified"
    as_of: AwareDatetime
    inventory: InventoryTotals
    sensors: SensorTotals
    alerts: AlertTotals
    incidents: IncidentTotals
    events: EventTotals


class PeerQuery(PageQuery):
    capture_segment_id: UUID | None = None
    observed_from: Time | None = None
    observed_until: Time | None = None

    @field_validator("observed_from", "observed_until")
    @classmethod
    def utc(cls, value: datetime | None) -> datetime | None:
        return EventQuery.utc(value)

    @model_validator(mode="after")
    def interval(self) -> "PeerQuery":
        if self.observed_from and self.observed_until and self.observed_from >= self.observed_until:
            raise ValueError("Time interval must be nonempty")
        return self


class PeerPosition(CursorPosition):
    capture_segment_id: UUID
    responder_ip: Address
    responder_port: int = Field(strict=True, ge=0, le=65535)
    transport: Transport


class IdentityConfidenceCounts(View):
    high: Count
    medium: Count
    low: Count
    unknown: Count

    def total(self) -> int:
        return sum(int(value) for value in (self.high, self.medium, self.low, self.unknown))


class ObservedPeer(View):
    capture_segment_id: UUID
    responder_ip: Address
    responder_port: int = Field(ge=0, le=65535)
    transport: Transport
    service: None = None
    source_type: Literal["fixture"] = "fixture"
    clock_basis: Literal["registered_fixture"] = "registered_fixture"
    event_count: Count
    identity_confidence_counts: IdentityConfidenceCounts
    skew_suspected_count: Count
    first_observed_at: AwareDatetime
    last_observed_at: AwareDatetime
    first_received_at: AwareDatetime
    last_received_at: AwareDatetime

    @model_validator(mode="after")
    def evidence(self) -> "ObservedPeer":
        if (
            int(self.event_count) < 1
            or self.identity_confidence_counts.total() != int(self.event_count)
            or int(self.skew_suspected_count) > int(self.event_count)
            or self.first_observed_at > self.last_observed_at
            or self.first_received_at > self.last_received_at
        ):
            raise ValueError("Inconsistent observed metadata")
        return self


class ObservedPeerPage(View):
    scope: Literal["retained_records"] = "retained_records"
    device_id: UUID
    items: tuple[ObservedPeer, ...] = Field(max_length=100)
    next_cursor: str | None = Field(max_length=2048)
