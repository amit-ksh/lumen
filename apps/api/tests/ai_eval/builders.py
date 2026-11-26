"""Build evidence bundles for the eval cases through the real assembly and projection code.

A case file holds a compact synthetic specification. Every bundle is produced by
``mediguard_api.ai.assembly.assemble`` from the same typed investigation DTOs the API uses,
so the minimization, aliasing and reference-graph validation under test are the real ones.
Human text and observed names in a spec are untrusted data and may carry injection strings.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from mediguard_api.ai.aliases import scoped_aliases
from mediguard_api.ai.assembly import SelectedEvidence, assemble
from mediguard_api.ai.schemas import EvidenceBundle
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.investigations.schemas import (
    DnsEvidence,
    EvidenceFact,
    EvidencePage,
    FailureSnapshotPage,
    FailureSnapshotView,
    IdentityEvidence,
    IdentityWitness,
    ManualIncidentView,
    NetworkAlertView,
    NetworkEvidence,
    SensorAlertView,
    SensorEpisodeView,
    SensorEvidence,
    SignalAlertView,
)

AT = datetime(2026, 11, 5, tzinfo=UTC)
CASE_ID = UUID(int=500)
TENANT_ID = UUID(int=900)
PROOF_SECRET = "fictional-ai-eval-purpose-fixture-" * 2  # pragma: allowlist secret
REASONS = {
    "NET-001": "peer_not_approved",
    "NET-002": "port_transport_not_approved",
    "NET-003": "failure_threshold",
    "NET-004": "connection_byte_limit_exceeded",
}
DEFAULT_PORT = {"NET-001": 443, "NET-002": 23, "NET-003": 8443, "NET-004": 443}
SHA = "b" * 64
NO_SNAPSHOTS = FailureSnapshotPage(applicable=False, items=(), next_cursor=None)


class SpecError(ValueError):
    pass


def _uid(alert_id: int, slot: int, index: int = 0) -> UUID:
    return UUID(int=alert_id * 1_000_000 + slot * 1_000 + index)


def _event(spec: dict[str, Any], event_id: UUID, state: str) -> EvidenceFact:
    rule = spec["rule"]
    return EvidenceFact(
        id=event_id,
        observed_at=AT,
        received_at=AT + timedelta(seconds=100),
        snapshot_at=AT + timedelta(seconds=101),
        source_session_id=UUID(int=2),
        sensor_id=UUID(int=3),
        capture_segment_id=UUID(int=4),
        source_type="fixture",
        clock_basis="registered_fixture",
        fixture_id=spec.get("fixture_id", "synthetic-fixture-label"),
        time_quality=spec.get("time_quality", "normal"),
        origin_ip="192.0.2.11",
        responder_ip=spec.get("responder_ip", "198.51.100.20"),
        responder_port=spec.get("port", DEFAULT_PORT[rule]),
        transport=spec.get("transport", "tcp"),
        connection_state=state,
        identity_status="resolved",
        identity_method="static_ip",
        identity_confidence="high",
        device_id=UUID(int=5),
        mapping_id=UUID(int=6),
        mapping_revision_id=UUID(int=7),
        baseline_id=UUID(int=8),
        baseline_revision_id=UUID(int=9),
        baseline_reason="active",
    )


def network(spec: dict[str, Any]) -> SelectedEvidence:
    rule = spec["rule"]
    count = spec.get("matches", 1)
    alert_id = spec.get("alert_id", 12)
    state = "S0" if rule == "NET-003" else spec.get("state", "SF")
    base = _event(spec, UUID(int=1), state)
    alert = NetworkAlertView(
        id=UUID(int=alert_id),
        title=spec.get("title", "Synthetic network alert"),
        description=spec.get("description", "Synthetic description"),
        rule_id=rule,
        rule_version=1,
        spec_sha256=SHA,
        evidence_confidence="high",
        created_at=AT,
        updated_at=AT,
        severity="medium",
        identity_confidence="high",
        device_id=base.device_id,
        responder_ip=base.responder_ip,
        responder_port=base.responder_port,
        transport=base.transport,
        bucket_at=AT,
        match_count=count,
        first_seen_at=AT,
        last_seen_at=AT,
    )
    items = tuple(
        NetworkEvidence(
            evaluation_id=_uid(alert_id, 2, i),
            reason=REASONS[rule],
            event=EvidenceFact.model_validate({**base.model_dump(), "id": _uid(alert_id, 1, i)}),
        )
        for i in range(min(3, count))
    )
    page = EvidencePage(
        items=items, next_cursor="sample." + "a" * 64 if count > 3 else None, total_matches=count
    )
    windows: tuple[FailureSnapshotView, ...] = ()
    if rule == "NET-003":
        built = []
        for i in range(min(3, count)):
            anchor = EvidenceFact.model_validate({**base.model_dump(), "id": _uid(alert_id, 3, i)})
            witnesses = tuple(
                EvidenceFact.model_validate(
                    {
                        **base.model_dump(),
                        "id": _uid(alert_id, 4, i * 5 + j),
                        "observed_at": AT - timedelta(seconds=j + 1),
                    }
                )
                for j in range(5)
            )
            built.append(
                FailureSnapshotView(
                    id=_uid(alert_id, 5, i),
                    evaluation_id=_uid(alert_id, 6, i) if count > 3 else items[i].evaluation_id,
                    source_session_id=base.source_session_id,
                    device_id=base.device_id,
                    qualifying_count=spec.get("qualifying", 6),
                    recorded_at=AT,
                    anchor=anchor,
                    witnesses=witnesses,
                )
            )
        windows = tuple(built)
        if count <= 3:
            page = EvidencePage(
                items=tuple(
                    NetworkEvidence(
                        evaluation_id=w.evaluation_id, reason="failure_threshold", event=w.anchor
                    )
                    for w in windows
                ),
                next_cursor=None,
                total_matches=count,
            )
    snapshots = FailureSnapshotPage(
        applicable=rule == "NET-003",
        items=windows,
        next_cursor="windows." + "b" * 64 if rule == "NET-003" and count > 3 else None,
    )
    return SelectedEvidence(alert, page, snapshots)


def sensor(spec: dict[str, Any]) -> SelectedEvidence:
    alert_id = spec.get("alert_id", 13)
    sequence = spec.get("sequence", 0)
    recovered = spec.get("recovered", True)
    episode = SensorEpisodeView(
        id=_uid(alert_id, 1),
        sensor_id=UUID(int=3),
        capture_segment_id=UUID(int=4),
        capture_mode=spec.get("capture_mode", "fixture"),
        enrolled_at=AT,
        basis_heartbeat_id=None if sequence == 0 else _uid(alert_id, 2),
        basis_sequence=str(sequence),
        basis_at=AT,
        reason="never_seen_overdue" if sequence == 0 else "heartbeat_overdue",
        started_at=AT + timedelta(seconds=180, microseconds=1),
        detected_at=AT + timedelta(seconds=181),
        recovery_heartbeat_id=_uid(alert_id, 3) if recovered else None,
        recovery_sequence=str(sequence + 1) if recovered else None,
        recovery_at=AT + timedelta(seconds=200) if recovered else None,
    )
    alert = SensorAlertView(
        id=UUID(int=alert_id),
        title=spec.get("title", "Synthetic sensor alert"),
        description=spec.get("description", "Synthetic description"),
        spec_sha256=SHA,
        evidence_confidence="high",
        created_at=episode.detected_at,
        updated_at=episode.detected_at,
        severity="low",
        identity_confidence="unknown",
        time_basis="server_time",
        episode=episode,
    )
    page = EvidencePage(items=(SensorEvidence(episode=episode),), next_cursor=None, total_matches=1)
    return SelectedEvidence(alert, page, NO_SNAPSHOTS)


def signal(spec: dict[str, Any]) -> SelectedEvidence:
    rule = spec["rule"]
    count = spec.get("matches", 1)
    alert_id = spec.get("alert_id", 14)
    family = "dns" if rule == "DNS-001" else "identity"
    confidence = spec.get("identity_confidence", "high" if rule == "DNS-001" else "medium")
    subject_kind = spec.get("subject_kind", "device" if rule == "DNS-001" else "segment_address")
    device_id = UUID(int=5) if subject_kind == "device" else None
    alert = SignalAlertView(
        id=UUID(int=alert_id),
        family=family,
        title=spec.get("title", "Synthetic signal alert"),
        description=spec.get("description", "Synthetic description"),
        rule_id=rule,
        rule_version=1,
        spec_sha256=SHA,
        severity=spec.get("severity", "low"),
        evidence_confidence=spec.get("evidence_confidence", "high"),
        identity_confidence=confidence,
        subject_kind=subject_kind,
        device_id=device_id,
        capture_segment_id=UUID(int=4),
        subject_ip="192.0.2.31" if subject_kind == "segment_address" else None,
        bucket_at=AT,
        match_count=count,
        first_seen_at=AT,
        last_seen_at=AT + timedelta(seconds=30),
        created_at=AT,
        updated_at=AT,
    )
    items: list[Any] = []
    names = spec.get("names", {})
    for i in range(min(3, count)):
        if rule == "DNS-001":
            items.append(
                DnsEvidence(
                    observation_id=_uid(alert_id, 1, i),
                    reason="domain_not_approved",
                    names_withheld=False,
                    observed_at=AT,
                    received_at=AT + timedelta(seconds=5),
                    time_quality="normal",
                    sensor_id=UUID(int=3),
                    capture_segment_id=UUID(int=4),
                    origin_ip="192.0.2.11",
                    responder_ip="198.51.100.53",
                    responder_port=53,
                    transport="udp",
                    qtype="A",
                    rcode="NOERROR",
                    identity_method="static_ip",
                    identity_confidence="high",
                    device_id=UUID(int=5),
                    mapping_id=UUID(int=6),
                    mapping_revision_id=UUID(int=7),
                    baseline_revision_id=UUID(int=9),
                    baseline_version=1,
                    baseline_state="active",
                    baseline_erased=False,
                    query=names.get("query", "unlisted.example.test"),
                    answers=("198.51.100.99",),
                    approved_domains=tuple(names.get("approved", ["approved.example.test"])),
                )
            )
        else:
            reason = (
                "bound_mac_new_address" if rule == "ID-001" else "address_claimed_by_multiple_macs"
            )
            items.append(
                IdentityEvidence(
                    evaluation_id=_uid(alert_id, 2, i),
                    observation_id=_uid(alert_id, 1, i),
                    rule_id=rule,
                    reason=reason,
                    macs_withheld=False,
                    observed_at=AT,
                    received_at=AT + timedelta(seconds=5),
                    time_quality="normal",
                    sensor_id=UUID(int=3),
                    capture_segment_id=UUID(int=4),
                    observation_kind="arp_observation",
                    address="192.0.2.31",
                    lease_seconds=None,
                    identity_method="arp_observation",
                    identity_confidence=confidence,
                    device_id=device_id,
                    binding_revision_id=None,
                    prior_address="192.0.2.30" if rule == "ID-001" else None,
                    window_seconds=60 if rule == "ID-002" else None,
                    mac="02:00:00:00:00:01",
                    witnesses=(
                        IdentityWitness(
                            observation_id=_uid(alert_id, 3, i),
                            observation_kind="arp_observation",
                            observed_at=AT,
                            mac="02:00:00:00:00:02",
                        ),
                    ),
                )
            )
    page = EvidencePage(
        items=tuple(items),
        next_cursor="sample." + "a" * 64 if count > 3 else None,
        total_matches=count,
    )
    return SelectedEvidence(alert, page, NO_SNAPSHOTS)


def build_bundle(spec: dict[str, Any]) -> EvidenceBundle:
    """Assemble one case spec; raises ValueError for evidence the assembler refuses."""
    selected: list[SelectedEvidence] = []
    severity: str | None = None
    for item in spec["alerts"]:
        kind = item["type"]
        if kind == "network":
            selected.append(network(item))
            severity = "medium"
        elif kind == "sensor":
            selected.append(sensor(item))
            severity = severity or "low"
        elif kind == "signal":
            selected.append(signal(item))
            severity = "medium" if item.get("severity", "low") == "medium" else severity or "low"
        else:
            raise SpecError("unknown alert type")
    count = spec.get("alert_count", len(selected))
    human = spec.get("case", {})
    case = ManualIncidentView(
        id=CASE_ID,
        title=human.get("title", "Synthetic investigation"),
        summary=human.get("summary", "Synthetic human summary for the case."),
        status=human.get("status", "open"),
        version=1,
        assigned_user_id=None,
        resolved_at=None,
        resolution_reason=None,
        severity_max=severity if count else None,  # type: ignore[arg-type]
        alert_count=count,
        created_at=AT,
        updated_at=AT,
    )
    aliases = scoped_aliases(SessionProofs(PROOF_SECRET), TENANT_ID, "manual", CASE_ID)
    return assemble(case, tuple(selected), aliases, AT)
