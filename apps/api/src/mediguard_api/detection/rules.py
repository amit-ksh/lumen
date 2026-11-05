import hashlib
import json
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address
from typing import Literal

SPECS: tuple[dict[str, object], ...] = (
    {
        "rule_id": "NET-001",
        "version": 1,
        "predicate": "responder_not_in_active_peer_snapshot",
        "identity": "unambiguous_high_static",
        "active_baseline_required": True,
        "severity": "medium",
        "confidence": "high",
        "grouping_seconds": 300,
    },
    {
        "rule_id": "NET-002",
        "version": 1,
        "predicate": "unapproved_port_transport",
        "identity": "unambiguous_high_static",
        "active_baseline_required": True,
        "service_labels": "not_evaluated",
        "severity": "medium",
        "confidence": "high",
        "grouping_seconds": 300,
    },
    {
        "rule_id": "NET-003",
        "version": 1,
        "predicate": "repeated_tcp_failures",
        "states": ["S0", "REJ"],
        "threshold": 5,
        "window_seconds": 60,
        "lateness_seconds": 30,
        "grouping_seconds": 300,
        "severity": "medium",
    },
)
SYS_SPEC: dict[str, object] = {
    "rule_id": "SYS-001",
    "version": 1,
    "predicate": "server_heartbeat_gap",
    "threshold_seconds": 180,
    "strictly_greater": True,
    "enrollment_grace_seconds": 180,
    "clock": "server_enrollment_or_receipt",
    "severity": "low",
    "evidence_confidence": "high",
    "device_identity_confidence": "unknown",
    "recovery": "next_accepted_heartbeat",
    "human_resolution": "unchanged",
}
SPECS = (*SPECS, SYS_SPEC)
BASELINE_RULES = ("NET-001", "NET-002")
SUPPORTED = (*BASELINE_RULES, "NET-003")


def spec_digest(spec: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@dataclass(frozen=True)
class Observation:
    identity_status: str
    identity_method: str
    identity_confidence: str
    baseline_reason: str
    responder_ip: IPv4Address | IPv6Address
    responder_port: int
    transport: str


@dataclass(frozen=True)
class Service:
    peer: IPv4Address | IPv6Address | None
    transport: str
    port: int | None


@dataclass(frozen=True)
class Decision:
    outcome: Literal["matched", "not_matched", "not_applicable"]
    reason: str


def evaluate(
    rule_id: str,
    event: Observation,
    peers: frozenset[IPv4Address | IPv6Address],
    services: tuple[Service, ...],
) -> Decision:
    if rule_id not in BASELINE_RULES:
        raise ValueError("unsupported_rule")
    if event.identity_status != "resolved":
        return Decision("not_applicable", "identity_unresolved")
    if event.identity_method != "static_ip" or event.identity_confidence != "high":
        return Decision("not_applicable", "identity_not_high")
    if event.baseline_reason != "active":
        return Decision("not_applicable", "baseline_not_active")
    if rule_id == "NET-001":
        return (
            Decision("not_matched", "within_baseline")
            if event.responder_ip in peers
            else Decision("matched", "peer_not_approved")
        )
    port = event.responder_port if event.transport in {"tcp", "udp"} else None
    permitted = any(
        item.transport == event.transport
        and item.port == port
        and item.peer in {None, event.responder_ip}
        for item in services
    )
    return (
        Decision("not_matched", "within_baseline")
        if permitted
        else Decision("matched", "port_transport_not_approved")
    )
