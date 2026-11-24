"""Bounded local evidence facts, separated from local-only record navigation."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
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

from mediguard_api.detection.worker import bucket
from mediguard_api.events.schemas import CounterText
from mediguard_api.investigations.registry import IncidentKind
from mediguard_api.investigations.schemas import Status

MAX_BUNDLE_BYTES = 262_144


def utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


At = Annotated[AwareDatetime, AfterValidator(utc)]
One = Annotated[int, Field(ge=1, le=1)]
Count = Annotated[int, Field(ge=1, le=2**31 - 1)]
Port = Annotated[int, Field(ge=0, le=65535)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
CaseRef = Annotated[str, Field(pattern=r"^case:[a-f0-9]{64}$")]
AlertRef = Annotated[str, Field(pattern=r"^alert:[a-f0-9]{64}$")]
EventRef = Annotated[str, Field(pattern=r"^event:[a-f0-9]{64}$")]
MatchRef = Annotated[str, Field(pattern=r"^match:[a-f0-9]{64}$")]
WindowRef = Annotated[str, Field(pattern=r"^window:[a-f0-9]{64}$")]
EpisodeRef = Annotated[str, Field(pattern=r"^episode:[a-f0-9]{64}$")]
SourceRef = Annotated[str, Field(pattern=r"^source:[a-f0-9]{64}$")]
SensorRef = Annotated[str, Field(pattern=r"^sensor:[a-f0-9]{64}$")]
SegmentRef = Annotated[str, Field(pattern=r"^segment:[a-f0-9]{64}$")]
DeviceRef = Annotated[str, Field(pattern=r"^device:[a-f0-9]{64}$")]
AddressRef = Annotated[str, Field(pattern=r"^address:[a-f0-9]{64}$")]
FixtureRef = Annotated[str, Field(pattern=r"^fixture:[a-f0-9]{64}$")]
MappingRef = Annotated[str, Field(pattern=r"^mapping:[a-f0-9]{64}$")]
MappingRevisionRef = Annotated[str, Field(pattern=r"^mapping_revision:[a-f0-9]{64}$")]
BaselineRef = Annotated[str, Field(pattern=r"^baseline:[a-f0-9]{64}$")]
BaselineRevisionRef = Annotated[str, Field(pattern=r"^baseline_revision:[a-f0-9]{64}$")]
HeartbeatRef = Annotated[str, Field(pattern=r"^heartbeat:[a-f0-9]{64}$")]
FactRef = Annotated[str, Field(pattern=r"^(?:case|alert|event|match|window|episode):[a-f0-9]{64}$")]
Transport = Literal["tcp", "udp", "icmp", "unknown"]
ConnectionState = Literal[
    "S0",
    "S1",
    "SF",
    "REJ",
    "S2",
    "S3",
    "RSTO",
    "RSTR",
    "RSTOS0",
    "RSTRH",
    "SH",
    "SHR",
    "OTH",
    "unrecognized",
]


class View(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
        hide_input_in_errors=True,
        json_schema_serialization_defaults_required=True,
    )


class CaseFact(View):
    ref: CaseRef
    kind: IncidentKind
    human_status: Status
    version: Count
    severity_max: Literal["low", "medium"] | None
    total_alerts: int = Field(ge=0, le=2**31 - 1)
    time_basis: Literal["source_event_time", "server_time", "human_record_time"]
    created_at: At
    updated_at: At
    alerts_truncated: bool

    @model_validator(mode="after")
    def semantics(self) -> "CaseFact":
        expected = {
            "network": "source_event_time",
            "sensor": "server_time",
            "manual": "human_record_time",
            "signal": "source_event_time",
        }
        if self.time_basis != expected[self.kind] or self.updated_at < self.created_at:
            raise ValueError("Invalid incident provenance")
        if (self.total_alerts == 0) != (self.severity_max is None):
            raise ValueError("Invalid incident severity basis")
        if self.kind == "manual" and self.total_alerts > 1000:
            raise ValueError("Manual incident bound")
        if self.kind == "network" and (self.total_alerts < 1 or self.severity_max != "medium"):
            raise ValueError("Invalid network incident facts")
        if self.kind == "sensor" and (self.total_alerts != 1 or self.severity_max != "low"):
            raise ValueError("Invalid sensor incident facts")
        if self.kind == "signal" and self.total_alerts < 1:
            raise ValueError("Invalid signal incident facts")
        return self


class AlertBase(View):
    ref: AlertRef
    rule_version: One
    spec_sha256: Digest
    evidence_confidence: Literal["high"]
    created_at: At
    updated_at: At


class NetworkAlertFact(AlertBase):
    kind: Literal["network"]
    rule_id: Literal["NET-001", "NET-002", "NET-003", "NET-004"]
    severity: Literal["medium"]
    identity_confidence: Literal["high"]
    time_basis: Literal["source_event_time"]
    device_ref: DeviceRef
    responder_ref: AddressRef
    responder_port: Port
    transport: Transport
    bucket_at: At
    first_seen_at: At
    last_seen_at: At
    total_matches: Count
    matches_truncated: bool
    windows_truncated: bool


class SensorAlertFact(AlertBase):
    kind: Literal["sensor"]
    rule_id: Literal["SYS-001"]
    severity: Literal["low"]
    identity_confidence: Literal["unknown"]
    time_basis: Literal["server_time"]
    episode_ref: EpisodeRef


class SignalAlertFact(View):
    """Signal alert facts without any observed name, address or evidence row (ADR-0060)."""

    ref: AlertRef
    kind: Literal["signal"]
    family: Literal["dns", "identity"]
    rule_id: Literal["DNS-001", "ID-001", "ID-002"]
    rule_version: One
    spec_sha256: Digest
    severity: Literal["low", "medium"]
    evidence_confidence: Literal["high", "medium"]
    identity_confidence: Literal["high", "medium", "low", "unknown"]
    time_basis: Literal["source_event_time"]
    subject_kind: Literal["device", "segment_address"]
    device_ref: DeviceRef | None
    bucket_at: At
    first_seen_at: At
    last_seen_at: At
    total_matches: Count
    evidence_names_excluded: Literal[True]
    created_at: At
    updated_at: At


AlertFact = Annotated[
    NetworkAlertFact | SensorAlertFact | SignalAlertFact, Field(discriminator="kind")
]


class EventFact(View):
    ref: EventRef
    observed_at: At
    received_at: At
    snapshot_at: At
    source_ref: SourceRef
    sensor_ref: SensorRef
    capture_segment_ref: SegmentRef
    source_type: Literal["fixture"]
    clock_basis: Literal["registered_fixture"]
    fixture_ref: FixtureRef
    time_quality: Literal["normal", "skew_suspected"]
    origin_ref: AddressRef
    responder_ref: AddressRef
    responder_port: Port
    transport: Transport
    connection_state: ConnectionState | None
    identity_status: Literal["resolved"]
    identity_method: Literal["static_ip"]
    identity_confidence: Literal["high"]
    device_ref: DeviceRef
    mapping_ref: MappingRef
    mapping_revision_ref: MappingRevisionRef
    baseline_ref: BaselineRef
    baseline_revision_ref: BaselineRevisionRef
    baseline_reason: Literal["active"]


class MatchFact(View):
    ref: MatchRef
    alert_ref: AlertRef
    event_ref: EventRef
    reason: Literal[
        "peer_not_approved",
        "port_transport_not_approved",
        "failure_threshold",
        "connection_byte_limit_exceeded",
    ]


class WindowFact(View):
    ref: WindowRef
    alert_ref: AlertRef
    match_ref: MatchRef
    source_ref: SourceRef
    device_ref: DeviceRef
    qualifying_count: int = Field(ge=5, le=10000)
    recorded_at: At
    threshold: Annotated[int, Field(ge=5, le=5)]
    window_seconds: Annotated[int, Field(ge=60, le=60)]
    anchor_ref: EventRef
    witness_refs: tuple[EventRef, ...] = Field(min_length=5, max_length=5)


class EpisodeFact(View):
    ref: EpisodeRef
    sensor_ref: SensorRef
    capture_segment_ref: SegmentRef
    capture_mode: Literal["fixture", "pcap_replay", "live"]
    capture_mode_basis: Literal["recorded_episode_declaration"]
    enrolled_at: At
    basis_heartbeat_ref: HeartbeatRef | None
    basis_sequence: CounterText
    basis_at: At
    reason: Literal["never_seen_overdue", "heartbeat_overdue"]
    started_at: At
    detected_at: At
    recovery_heartbeat_ref: HeartbeatRef | None
    recovery_sequence: CounterText | None
    recovery_at: At | None
    threshold_seconds: Annotated[int, Field(ge=180, le=180)]
    strictly_greater: Literal[True]

    @field_validator("strictly_greater", mode="before")
    @classmethod
    def exact_boolean(cls, value: object) -> object:
        if type(value) is not bool:
            raise ValueError("Gap threshold comparison must be a boolean")
        return value

    @model_validator(mode="after")
    def receipt_basis(self) -> "EpisodeFact":
        sequence = int(self.basis_sequence)
        if sequence >= 2**63:
            raise ValueError("Invalid receipt sequence")
        if sequence == 0:
            if (
                self.basis_heartbeat_ref is not None
                or self.reason != "never_seen_overdue"
                or self.basis_at != self.enrolled_at
            ):
                raise ValueError("Invalid enrollment basis")
        elif self.basis_heartbeat_ref is None or self.reason != "heartbeat_overdue":
            raise ValueError("Invalid heartbeat basis")
        if (
            self.started_at != self.basis_at + timedelta(seconds=180, microseconds=1)
            or self.detected_at < self.started_at
        ):
            raise ValueError("Invalid server-time gap threshold")
        recovery = (self.recovery_heartbeat_ref, self.recovery_sequence, self.recovery_at)
        if any(value is not None for value in recovery):
            if (
                any(value is None for value in recovery)
                or int(self.recovery_sequence or "0") != sequence + 1
                or self.recovery_at is None
                or self.recovery_at < self.started_at
                or int(self.recovery_sequence or "0") >= 2**63
            ):
                raise ValueError("Invalid next-receipt recovery")
        return self


class BundleFacts(View):
    data_class: Literal["synthetic_network_metadata"] = "synthetic_network_metadata"
    interpretation: Literal["investigative_signals_require_human_review"] = (
        "investigative_signals_require_human_review"
    )
    case: CaseFact
    alerts: tuple[AlertFact, ...] = Field(max_length=5)
    events: tuple[EventFact, ...] = Field(max_length=105)
    matches: tuple[MatchFact, ...] = Field(max_length=30)
    windows: tuple[WindowFact, ...] = Field(max_length=15)
    episodes: tuple[EpisodeFact, ...] = Field(max_length=5)

    @model_validator(mode="after")
    def reference_graph(self) -> "BundleFacts":
        groups = (self.alerts, self.events, self.matches, self.windows, self.episodes)
        all_refs = [self.case.ref, *(fact.ref for group in groups for fact in group)]
        if len(all_refs) != len(set(all_refs)):
            raise ValueError("Duplicate evidence reference")
        if len(self.alerts) != min(5, self.case.total_alerts) or self.case.alerts_truncated != (
            len(self.alerts) < self.case.total_alerts
        ):
            raise ValueError("Invalid incident sample boundary")
        alerts = {fact.ref: fact for fact in self.alerts}
        events = {fact.ref: fact for fact in self.events}
        matches = {fact.ref: fact for fact in self.matches}
        episodes = {fact.ref: fact for fact in self.episodes}
        used_events: set[str] = set()
        used_episodes: set[str] = set()
        reasons = {
            "NET-001": "peer_not_approved",
            "NET-002": "port_transport_not_approved",
            "NET-003": "failure_threshold",
            "NET-004": "connection_byte_limit_exceeded",
        }
        for alert in self.alerts:
            if self.case.kind != "manual" and alert.kind != self.case.kind:
                raise ValueError("Wrong incident alert kind")
            if alert.updated_at < alert.created_at:
                raise ValueError("Invalid alert record time")
            if isinstance(alert, SensorAlertFact):
                if alert.episode_ref not in episodes:
                    raise ValueError("Missing sensor episode")
                used_episodes.add(alert.episode_ref)
            elif isinstance(alert, SignalAlertFact):
                if (
                    alert.first_seen_at > alert.last_seen_at
                    or any(item.alert_ref == alert.ref for item in self.matches)
                    or any(item.alert_ref == alert.ref for item in self.windows)
                ):
                    raise ValueError("Invalid signal alert facts")
            else:
                selected = [item for item in self.matches if item.alert_ref == alert.ref]
                windows = [item for item in self.windows if item.alert_ref == alert.ref]
                match_limit = 6 if alert.rule_id == "NET-003" else 3
                if not 1 <= len(selected) <= min(
                    match_limit, alert.total_matches
                ) or alert.matches_truncated != (len(selected) < alert.total_matches):
                    raise ValueError("Invalid match sample boundary")
                if alert.first_seen_at > alert.last_seen_at:
                    raise ValueError("Invalid source-event interval")
                if len(windows) > 3:
                    raise ValueError("Failure-window sample bound")
                if alert.rule_id == "NET-003":
                    if not windows:
                        raise ValueError("Missing original failure-window sample")
                    if not alert.windows_truncated and {item.ref for item in selected} - {
                        item.match_ref for item in windows
                    }:
                        raise ValueError("Undisclosed partial failure-window sample")
                elif windows or alert.windows_truncated:
                    raise ValueError("Unexpected failure-window facts")
        for match in self.matches:
            matched_alert = alerts.get(match.alert_ref)
            event = events.get(match.event_ref)
            if (
                not isinstance(matched_alert, NetworkAlertFact)
                or event is None
                or match.reason != reasons[matched_alert.rule_id]
            ):
                raise ValueError("Dangling or mismatched match reference")
            if (event.device_ref, event.responder_ref, event.responder_port, event.transport) != (
                matched_alert.device_ref,
                matched_alert.responder_ref,
                matched_alert.responder_port,
                matched_alert.transport,
            ):
                raise ValueError("Match tuple does not match its matched_alert")
            if (
                not matched_alert.first_seen_at <= event.observed_at <= matched_alert.last_seen_at
                or bucket(event.observed_at) != matched_alert.bucket_at
            ):
                raise ValueError("Matched event time contradicts its alert")
            used_events.add(event.ref)
        for window in self.windows:
            window_alert = alerts.get(window.alert_ref)
            window_match = matches.get(window.match_ref)
            anchor = events.get(window.anchor_ref)
            if (
                not isinstance(window_alert, NetworkAlertFact)
                or window_alert.rule_id != "NET-003"
                or window_match is None
                or window_match.alert_ref != window_alert.ref
                or anchor is None
                or window_match.event_ref != anchor.ref
            ):
                raise ValueError("Dangling original window reference")
            if (
                len(set(window.witness_refs)) != 5
                or (window.qualifying_count == 5 and window.anchor_ref not in window.witness_refs)
                or anchor.source_ref != window.source_ref
                or anchor.device_ref != window.device_ref
                or anchor.transport != "tcp"
                or anchor.connection_state not in {"S0", "REJ"}
            ):
                raise ValueError("Invalid original window basis")
            used_events.add(anchor.ref)
            for witness_ref in window.witness_refs:
                event = events.get(witness_ref)
                if (
                    event is None
                    or (
                        event.source_ref,
                        event.device_ref,
                        event.responder_ref,
                        event.responder_port,
                        event.transport,
                    )
                    != (
                        window.source_ref,
                        window.device_ref,
                        anchor.responder_ref,
                        anchor.responder_port,
                        "tcp",
                    )
                    or event.connection_state not in {"S0", "REJ"}
                    or not anchor.observed_at - timedelta(seconds=60)
                    < event.observed_at
                    <= anchor.observed_at
                ):
                    raise ValueError("Invalid original failure witness")
                used_events.add(event.ref)
        if used_events != set(events) or used_episodes != set(episodes):
            raise ValueError("Orphan evidence fact")
        return self


class LocalReference(View):
    ref: FactRef
    resource: Literal[
        "incident", "alert", "event", "evaluation", "failure_snapshot", "sensor_episode"
    ]
    record_id: UUID
    kind: IncidentKind
    parent_alert_id: UUID | None


def canonical_facts(facts: BundleFacts) -> bytes:
    return json.dumps(
        facts.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


class EvidenceBundle(View):
    schema_version: One = 1
    prepared_at: At
    facts_sha256: Digest
    minimized_evidence: BundleFacts
    local_references: tuple[LocalReference, ...] = Field(max_length=161)

    @model_validator(mode="after")
    def local_navigation(self) -> "EvidenceBundle":
        facts = self.minimized_evidence
        expected: dict[str, tuple[str, str]] = {facts.case.ref: ("incident", facts.case.kind)}
        expected.update({event.ref: ("event", "network") for event in facts.events})
        expected.update({match.ref: ("evaluation", "network") for match in facts.matches})
        expected.update({window.ref: ("failure_snapshot", "network") for window in facts.windows})
        expected.update({episode.ref: ("sensor_episode", "sensor") for episode in facts.episodes})
        expected.update({alert.ref: ("alert", alert.kind) for alert in facts.alerts})
        local = {entry.ref: entry for entry in self.local_references}
        if len(local) != len(self.local_references) or set(local) != set(expected):
            raise ValueError("Missing or duplicate local navigation reference")
        keys = {(entry.resource, entry.kind, entry.record_id) for entry in self.local_references}
        if len(keys) != len(local):
            raise ValueError("Duplicate local resource identity")
        parents: dict[str, set[str]] = {ref: set() for ref in local}
        for match in facts.matches:
            parents[match.ref].add(match.alert_ref)
            parents[match.event_ref].add(match.alert_ref)
        for window in facts.windows:
            for ref in [window.ref, window.anchor_ref, *window.witness_refs]:
                parents[ref].add(window.alert_ref)
        for alert in facts.alerts:
            if isinstance(alert, SensorAlertFact):
                parents[alert.episode_ref].add(alert.ref)
        for ref, entry in local.items():
            if (entry.resource, entry.kind) != expected[ref]:
                raise ValueError("Local reference kind does not match its fact")
            allowed = {local[parent].record_id for parent in parents[ref]}
            if (allowed and entry.parent_alert_id not in allowed) or (
                not allowed and entry.parent_alert_id is not None
            ):
                raise ValueError("Foreign local parent reference")
        digest = hashlib.sha256(canonical_facts(facts)).hexdigest()
        if self.facts_sha256 != digest:
            raise ValueError("Evidence digest mismatch")
        if len(self.model_dump_json().encode("utf-8")) > MAX_BUNDLE_BYTES:
            raise ValueError("Evidence bundle byte bound")
        return self


def make_bundle(
    facts: BundleFacts, local: tuple[dict[str, object], ...], prepared_at: datetime
) -> EvidenceBundle:
    return EvidenceBundle(
        prepared_at=prepared_at,
        facts_sha256=hashlib.sha256(canonical_facts(facts)).hexdigest(),
        minimized_evidence=facts,
        local_references=tuple(LocalReference.model_validate(entry) for entry in local),
    )
