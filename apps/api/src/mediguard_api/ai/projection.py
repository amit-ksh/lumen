"""Explicit projections from approved local investigation DTOs to minimized facts."""

from collections.abc import Callable
from typing import cast, get_args
from uuid import UUID

from mediguard_api.ai.schemas import (
    CaseFact,
    ConnectionState,
    EpisodeFact,
    EventFact,
    MatchFact,
    NetworkAlertFact,
    SensorAlertFact,
    SignalAlertFact,
    WindowFact,
)
from mediguard_api.investigations.schemas import (
    EvidenceFact,
    FailureSnapshotView,
    IncidentView,
    NetworkAlertView,
    NetworkEvidence,
    SensorAlertView,
    SensorEpisodeView,
    SignalAlertView,
)

Aliases = Callable[[str, UUID | str], str]
CONNECTION_STATES = frozenset(get_args(ConnectionState))


def connection_state(value: str | None) -> ConnectionState | None:
    if value is None:
        return None
    return cast(ConnectionState, value) if value in CONNECTION_STATES else "unrecognized"


def project_case(case: IncidentView, sampled_alerts: int, alias: Aliases) -> CaseFact:
    return CaseFact(
        ref=alias("case", f"{case.kind}:{case.id}"),
        kind=case.kind,
        human_status=case.status,
        version=case.version,
        severity_max=case.severity_max,
        total_alerts=case.alert_count,
        time_basis=case.time_basis,
        created_at=case.created_at,
        updated_at=case.updated_at,
        alerts_truncated=sampled_alerts < case.alert_count,
    )


def project_event(event: EvidenceFact, alias: Aliases) -> EventFact:
    if (
        event.baseline_reason != "active"
        or event.baseline_id is None
        or event.baseline_revision_id is None
    ):
        raise ValueError("Original positive policy snapshot is incomplete")
    return EventFact(
        ref=alias("event", event.id),
        observed_at=event.observed_at,
        received_at=event.received_at,
        snapshot_at=event.snapshot_at,
        source_ref=alias("source", event.source_session_id),
        sensor_ref=alias("sensor", event.sensor_id),
        capture_segment_ref=alias("segment", event.capture_segment_id),
        source_type=event.source_type,
        clock_basis=event.clock_basis,
        fixture_ref=alias("fixture", event.fixture_id),
        time_quality=event.time_quality,
        origin_ref=alias("address", str(event.origin_ip)),
        responder_ref=alias("address", str(event.responder_ip)),
        responder_port=event.responder_port,
        transport=event.transport,
        connection_state=connection_state(event.connection_state),
        identity_status=event.identity_status,
        identity_method=event.identity_method,
        identity_confidence=event.identity_confidence,
        device_ref=alias("device", event.device_id),
        mapping_ref=alias("mapping", event.mapping_id),
        mapping_revision_ref=alias("mapping_revision", event.mapping_revision_id),
        baseline_ref=alias("baseline", event.baseline_id),
        baseline_revision_ref=alias("baseline_revision", event.baseline_revision_id),
        baseline_reason=event.baseline_reason,
    )


def project_network_alert(
    alert: NetworkAlertView,
    represented_matches: int,
    windows_truncated: bool,
    alias: Aliases,
) -> NetworkAlertFact:
    return NetworkAlertFact(
        ref=alias("alert", f"network:{alert.id}"),
        kind=alert.kind,
        rule_id=alert.rule_id,
        rule_version=alert.rule_version,
        spec_sha256=alert.spec_sha256,
        severity=alert.severity,
        evidence_confidence=alert.evidence_confidence,
        identity_confidence=alert.identity_confidence,
        time_basis=alert.time_basis,
        device_ref=alias("device", alert.device_id),
        responder_ref=alias("address", str(alert.responder_ip)),
        responder_port=alert.responder_port,
        transport=alert.transport,
        bucket_at=alert.bucket_at,
        first_seen_at=alert.first_seen_at,
        last_seen_at=alert.last_seen_at,
        total_matches=alert.match_count,
        matches_truncated=represented_matches < alert.match_count,
        windows_truncated=windows_truncated,
        created_at=alert.created_at,
        updated_at=alert.updated_at,
    )


def project_sensor_alert(alert: SensorAlertView, alias: Aliases) -> SensorAlertFact:
    return SensorAlertFact(
        ref=alias("alert", f"sensor:{alert.id}"),
        kind=alert.kind,
        rule_id=alert.rule_id,
        rule_version=alert.rule_version,
        spec_sha256=alert.spec_sha256,
        severity=alert.severity,
        evidence_confidence=alert.evidence_confidence,
        identity_confidence=alert.identity_confidence,
        time_basis=alert.time_basis,
        episode_ref=alias("episode", alert.episode.id),
        created_at=alert.created_at,
        updated_at=alert.updated_at,
    )


def project_episode(episode: SensorEpisodeView, alias: Aliases) -> EpisodeFact:
    return EpisodeFact(
        ref=alias("episode", episode.id),
        sensor_ref=alias("sensor", episode.sensor_id),
        capture_segment_ref=alias("segment", episode.capture_segment_id),
        capture_mode=episode.capture_mode,
        capture_mode_basis="recorded_episode_declaration",
        enrolled_at=episode.enrolled_at,
        basis_heartbeat_ref=(
            alias("heartbeat", episode.basis_heartbeat_id)
            if episode.basis_heartbeat_id is not None
            else None
        ),
        basis_sequence=episode.basis_sequence,
        basis_at=episode.basis_at,
        reason=episode.reason,
        started_at=episode.started_at,
        detected_at=episode.detected_at,
        recovery_heartbeat_ref=(
            alias("heartbeat", episode.recovery_heartbeat_id)
            if episode.recovery_heartbeat_id is not None
            else None
        ),
        recovery_sequence=episode.recovery_sequence,
        recovery_at=episode.recovery_at,
        threshold_seconds=episode.threshold_seconds,
        strictly_greater=episode.strictly_greater,
    )


def project_match(alert_id: UUID, evidence: NetworkEvidence, alias: Aliases) -> MatchFact:
    return MatchFact(
        ref=alias("match", evidence.evaluation_id),
        alert_ref=alias("alert", f"network:{alert_id}"),
        event_ref=alias("event", evidence.event.id),
        reason=evidence.reason,
    )


def project_window(alert_id: UUID, window: FailureSnapshotView, alias: Aliases) -> WindowFact:
    return WindowFact(
        ref=alias("window", window.id),
        alert_ref=alias("alert", f"network:{alert_id}"),
        match_ref=alias("match", window.evaluation_id),
        source_ref=alias("source", window.source_session_id),
        device_ref=alias("device", window.device_id),
        qualifying_count=window.qualifying_count,
        recorded_at=window.recorded_at,
        threshold=window.threshold,
        window_seconds=window.window_seconds,
        anchor_ref=alias("event", window.anchor.id),
        witness_refs=tuple(alias("event", event.id) for event in window.witnesses),
    )


def project_signal_alert(alert: SignalAlertView, alias: Aliases) -> SignalAlertFact:
    return SignalAlertFact(
        ref=alias("alert", f"signal:{alert.id}"),
        kind=alert.kind,
        family=alert.family,
        rule_id=alert.rule_id,
        rule_version=alert.rule_version,
        spec_sha256=alert.spec_sha256,
        severity=alert.severity,
        evidence_confidence=alert.evidence_confidence,
        identity_confidence=alert.identity_confidence,
        time_basis=alert.time_basis,
        subject_kind=alert.subject_kind,
        device_ref=alias("device", alert.device_id) if alert.device_id is not None else None,
        bucket_at=alert.bucket_at,
        first_seen_at=alert.first_seen_at,
        last_seen_at=alert.last_seen_at,
        total_matches=alert.match_count,
        evidence_names_excluded=True,
        created_at=alert.created_at,
        updated_at=alert.updated_at,
    )
