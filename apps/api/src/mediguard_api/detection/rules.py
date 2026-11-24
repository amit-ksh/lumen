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
VOLUME_SPEC: dict[str, object] = {
    "rule_id": "NET-004",
    "version": 1,
    "predicate": "origin_plus_response_bytes_exceed_original_approved_limit",
    "identity": "unambiguous_high_static",
    "active_baseline_required": True,
    "counters": "both_recorded_required",
    "comparison": "exact_integer_strictly_greater",
    "limit": "original_baseline_revision",
    "severity": "medium",
    "confidence": "high",
    "grouping_seconds": 300,
}
SPECS = (*SPECS, SYS_SPEC, VOLUME_SPEC)
# SPECS is the frozen connection and sensor catalog backing the rule queue (digests pinned by
# test). Rules that write signal alerts live in SIGNAL_SPECS; CATALOG is every rule_definitions
# row (ADR-0060, which supersedes the ADR-0047 "outside the catalog" paragraph).
DNS_SPEC: dict[str, object] = {
    "rule_id": "DNS-001",
    "version": 1,
    "predicate": "query_suffix_not_in_active_approved_domain_snapshot",
    "identity": "unambiguous_high_static",
    "active_baseline_required": True,
    "domain_snapshot_required": True,
    "normalization": "lowercase_idna_trailing_dot_stripped",
    "match": "label_boundary_suffix",
    "severity": "low",
    "evidence_confidence": "high",
    "grouping_seconds": 300,
    "grouping_key": "device_bucket",
    "input": "synthetic_reserved_names_only",
}
SIGNAL_SPECS: tuple[dict[str, object], ...] = (DNS_SPEC,)
CATALOG: tuple[dict[str, object], ...] = (*SPECS, *SIGNAL_SPECS)
# Alert family per signal rule. Kept outside the spec JSON so no digest changes.
RULE_FAMILY: dict[str, str] = {"DNS-001": "dns"}
BASELINE_RULES = ("NET-001", "NET-002", "NET-004")
DEFAULT_EVENT_RULES = ("NET-001", "NET-002", "NET-003")
SUPPORTED = (*DEFAULT_EVENT_RULES, "NET-004")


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
    origin_bytes: int | None = None
    response_bytes: int | None = None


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
    connection_byte_limit: int | None = None,
) -> Decision:
    if rule_id not in BASELINE_RULES:
        raise ValueError("unsupported_rule")
    if event.identity_status != "resolved":
        return Decision("not_applicable", "identity_unresolved")
    if event.identity_method != "static_ip" or event.identity_confidence != "high":
        return Decision("not_applicable", "identity_not_high")
    if event.baseline_reason != "active":
        return Decision("not_applicable", "baseline_not_active")
    if rule_id == "NET-004":
        if connection_byte_limit is None:
            return Decision("not_applicable", "volume_not_configured")
        if event.origin_bytes is None or event.response_bytes is None:
            return Decision("not_applicable", "connection_counters_unavailable")
        return (
            Decision("matched", "connection_byte_limit_exceeded")
            if event.origin_bytes + event.response_bytes > connection_byte_limit
            else Decision("not_matched", "within_connection_byte_limit")
        )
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


DNS_REASONS = (
    "identity_unresolved",
    "identity_not_high",
    "baseline_not_active",
    "domain_baseline_not_configured",
    "within_approved_domains",
    "domain_not_approved",
)


def evaluate_dns(
    *,
    identity_status: str,
    identity_method: str,
    identity_confidence: str,
    baseline_reason: str,
    query: str,
    approved_domains: tuple[str, ...],
) -> Decision:
    """DNS-001 v1. Names are already normalized; matching is label-bounded, never substring."""
    if identity_status != "resolved":
        return Decision("not_applicable", "identity_unresolved")
    if identity_method != "static_ip" or identity_confidence != "high":
        return Decision("not_applicable", "identity_not_high")
    if baseline_reason != "active":
        return Decision("not_applicable", "baseline_not_active")
    if not approved_domains:
        return Decision("not_applicable", "domain_baseline_not_configured")
    if any(query == item or query.endswith("." + item) for item in approved_domains):
        return Decision("not_matched", "within_approved_domains")
    return Decision("matched", "domain_not_approved")
