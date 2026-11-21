from datetime import UTC, datetime, timedelta, timezone
from ipaddress import ip_address

import pytest
from mediguard_api.detection.rules import Observation, Service, evaluate
from mediguard_api.detection.worker import bucket

PEER = ip_address("198.51.100.20")
OTHER = ip_address("198.51.100.21")


def observation(**overrides):
    return Observation(
        **{
            "identity_status": "resolved",
            "identity_method": "static_ip",
            "identity_confidence": "high",
            "baseline_reason": "active",
            "responder_ip": PEER,
            "responder_port": 443,
            "transport": "tcp",
            **overrides,
        }
    )


@pytest.mark.parametrize("rule", ["NET-001", "NET-002", "NET-004"])
@pytest.mark.parametrize(
    "change,reason",
    [
        ({"identity_status": "unknown"}, "identity_unresolved"),
        ({"identity_status": "ambiguous"}, "identity_unresolved"),
        ({"identity_confidence": "low"}, "identity_not_high"),
        ({"identity_confidence": "medium"}, "identity_not_high"),
        ({"identity_method": "unresolved"}, "identity_not_high"),
        ({"baseline_reason": "missing"}, "baseline_not_active"),
        ({"baseline_reason": "expired"}, "baseline_not_active"),
        ({"baseline_reason": "retired"}, "baseline_not_active"),
        ({"baseline_reason": "not_yet_effective"}, "baseline_not_active"),
    ],
)
def test_insufficient_identity_or_configuration_is_not_a_blanket_alert(rule, change, reason):
    result = evaluate(rule, observation(**change), frozenset(), ())
    assert (result.outcome, result.reason) == ("not_applicable", reason)


def test_peer_predicate_distinguishes_explicit_empty_from_approved_peer():
    assert evaluate("NET-001", observation(), frozenset({PEER}), ()).outcome == "not_matched"
    assert evaluate("NET-001", observation(), frozenset(), ()).reason == "peer_not_approved"
    assert evaluate("NET-001", observation(), frozenset({OTHER}), ()).outcome == "matched"


@pytest.mark.parametrize(
    "services,expected",
    [
        ((Service(None, "tcp", 443),), "not_matched"),
        ((Service(PEER, "tcp", 443),), "not_matched"),
        ((Service(OTHER, "tcp", 443),), "matched"),
        ((Service(None, "udp", 443),), "matched"),
        ((Service(None, "tcp", 80),), "matched"),
        ((), "matched"),
    ],
)
def test_port_transport_and_peer_scope_are_independent_of_observed_service(services, expected):
    assert evaluate("NET-002", observation(), frozenset({PEER}), services).outcome == expected


@pytest.mark.parametrize("transport", ["icmp", "unknown"])
def test_non_port_protocol_policy_does_not_treat_icmp_type_code_as_application_port(transport):
    event = observation(transport=transport, responder_port=8)
    assert (
        evaluate("NET-002", event, frozenset({PEER}), (Service(None, transport, None),)).outcome
        == "not_matched"
    )


def test_unsupported_rule_is_not_replaced_by_a_fake_decision():
    with pytest.raises(ValueError, match="unsupported_rule"):
        evaluate("NET-003", observation(), frozenset(), ())


def test_five_minute_source_buckets_have_exact_utc_edges_without_float_timestamps():
    edge = datetime(2026, 11, 5, 6, 30, tzinfo=UTC)
    assert bucket(edge - timedelta(microseconds=1)) == edge - timedelta(minutes=5)
    assert bucket(edge) == edge
    assert bucket(edge.astimezone(timezone(timedelta(hours=5, minutes=30)))) == edge
    assert bucket(datetime.max.replace(tzinfo=UTC)).minute == 55


@pytest.mark.parametrize(
    "origin,response,limit,outcome,reason",
    [
        (0, 0, 1, "not_matched", "within_connection_byte_limit"),
        (200, 299, 500, "not_matched", "within_connection_byte_limit"),
        (200, 300, 500, "not_matched", "within_connection_byte_limit"),
        (200, 301, 500, "matched", "connection_byte_limit_exceeded"),
        (None, 1000, 500, "not_applicable", "connection_counters_unavailable"),
        (1000, None, 500, "not_applicable", "connection_counters_unavailable"),
        (None, None, 500, "not_applicable", "connection_counters_unavailable"),
        (1000, 1000, None, "not_applicable", "volume_not_configured"),
        (2**53 + 1, 0, 2**53, "matched", "connection_byte_limit_exceeded"),
        (2**63 - 1, 2**63 - 1, 2**63 - 1, "matched", "connection_byte_limit_exceeded"),
    ],
)
def test_connection_volume_requires_both_exact_original_counters(
    origin, response, limit, outcome, reason
):
    result = evaluate(
        "NET-004",
        observation(origin_bytes=origin, response_bytes=response),
        frozenset(),
        (),
        limit,
    )
    assert (result.outcome, result.reason) == (outcome, reason)
