import base64
import json
from datetime import UTC, datetime
from ipaddress import ip_address
from uuid import uuid4

import pytest
from mediguard_api import pagination
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.errors import ApiError
from mediguard_api.events.schemas import EventQuery
from mediguard_api.monitoring.schemas import (
    EventTotals,
    InventoryTotals,
    ObservedPeer,
    PeerPosition,
    PeerQuery,
    SensorTotals,
    count_text,
)
from pydantic import ValidationError


@pytest.mark.parametrize(
    "value", [None, True, -1, 2**63, 1.5, "01", "-1", "1.0", "1e2", "١", "9" * 20]
)
def test_counts_cannot_coerce_invalid_or_inexact_values(value):
    with pytest.raises(ValueError):
        count_text(value)


def test_int64_counts_remain_exact_strings_and_partitions_are_checked():
    maximum = str(2**63 - 1)
    value = InventoryTotals.model_validate(
        {"registered": 2**63 - 1, "active": maximum, "archived": 0}
    )
    assert value.model_dump() == {"registered": maximum, "active": maximum, "archived": "0"}
    with pytest.raises(ValidationError):
        InventoryTotals.model_validate({"registered": 3, "active": 2, "archived": 2})
    with pytest.raises(ValidationError):
        SensorTotals.model_validate(
            {
                "registered": 1,
                "recent_contact": 1,
                "stale_contact": 0,
                "unknown_contact": 0,
                "clock_uncertain": 1,
                "latest_received_at": None,
            }
        )
    with pytest.raises(ValidationError):
        EventTotals.model_validate(
            {
                "retained": 1,
                "resolved_identity": 0,
                "unknown_identity": 0,
                "ambiguous_identity": 0,
                "skew_suspected": 0,
                "latest_observed_at": None,
                "latest_received_at": None,
            }
        )


def test_original_event_filter_context_is_exact_when_new_ports_are_absent():
    previous = (
        '{"device_id":null,"sensor_id":null,"capture_segment_id":null,'
        '"source_session_id":null,"origin_ip":null,"responder_ip":null,'
        '"transport":null,"identity_status":null,"time_quality":null,'
        '"observed_from":null,"observed_until":null}'
    )
    assert EventQuery().canonical_filters() == previous
    assert EventQuery(origin_port=None, responder_port=None).canonical_filters() == previous
    changed = EventQuery(origin_port=0, responder_port=65535).canonical_filters()
    assert changed == previous[:-1] + ',"origin_port":0,"responder_port":65535}'


@pytest.mark.parametrize("value", [True, -1, 65536, "1.0", "1e2", "+1", " 1", "١", "9" * 6])
def test_port_filters_are_strict_decimal_bounded_values(value):
    with pytest.raises(ValidationError):
        EventQuery(origin_port=value)
    with pytest.raises(ValidationError):
        EventQuery(responder_port=value)


def test_factored_signing_preserves_the_original_position_protocol_bytes():
    proofs = SessionProofs("fictional-monitoring-cursor-proof-" * 2)
    binding = pagination.binding(proofs, uuid4(), uuid4(), "events-v1", "{}")
    identifier = uuid4()
    at = datetime(2026, 11, 6, 0, 0, 0, 123456, tzinfo=UTC)
    for kind, version in [(None, None), ("network", None), ("sensor", None), ("manual", 7)]:
        previous = {"binding": binding, "at": "2026-11-06T00:00:00.123456Z", "id": str(identifier)}
        if kind is not None:
            previous["kind"] = kind
        if version is not None:
            previous["version"] = version
        data = json.dumps(previous, separators=(",", ":")).encode()
        expected = (
            base64.urlsafe_b64encode(data).decode().rstrip("=")
            + "."
            + proofs.cursor_signature(b"position:" + data)
        )
        current = pagination.encode(proofs, binding, at, identifier, kind=kind, version=version)
        assert current == expected
        decoded = pagination.decode(proofs, binding, expected)
        assert (decoded.at, decoded.id, decoded.kind, decoded.version) == (
            at,
            identifier,
            kind,
            version,
        )


def test_peer_position_uses_real_endpoint_keys_and_rejects_other_payload_types():
    proofs = SessionProofs("fictional-monitoring-cursor-proof-" * 2)
    binding = pagination.binding(proofs, uuid4(), uuid4(), "device-peers-v1", "{}")
    position = PeerPosition(
        binding=binding,
        capture_segment_id=uuid4(),
        responder_ip=ip_address("2001:db8::1"),
        responder_port=0,
        transport="tcp",
    )
    token = pagination.encode_payload(proofs, position)
    assert proofs.locate(token) is None
    assert pagination.decode_payload(proofs, binding, token, PeerPosition) == position
    with pytest.raises(ApiError):
        pagination.decode(proofs, binding, token)
    old = pagination.encode(proofs, binding, datetime.now(UTC), uuid4())
    with pytest.raises(ApiError):
        pagination.decode_payload(proofs, binding, old, PeerPosition)
    with pytest.raises(ApiError):
        pagination.decode_payload(proofs, "0" * 64, token, PeerPosition)


def test_peer_filters_are_closed_and_preserve_original_time_precision():
    value = PeerQuery(observed_from="2026-11-06T05:30:00.123456+05:30")
    assert value.observed_from == datetime(2026, 11, 6, 0, 0, 0, 123456, tzinfo=UTC)
    for values in [
        {"tenant_id": str(uuid4())},
        {"limit": "1.0"},
        {"observed_from": "2026-11-06T00:00:00.1234567Z"},
        {"observed_from": "2026-11-06T00:00:00Z", "observed_until": "2026-11-05T00:00:00Z"},
    ]:
        with pytest.raises(ValidationError):
            PeerQuery.model_validate(values)


def test_observed_peer_requires_consistent_original_counts_and_ranges():
    data = {
        "capture_segment_id": uuid4(),
        "responder_ip": "192.0.2.30",
        "responder_port": 443,
        "transport": "tcp",
        "event_count": 2,
        "identity_confidence_counts": {"high": 1, "medium": 1, "low": 0, "unknown": 0},
        "skew_suspected_count": 1,
        "first_observed_at": "2026-11-04T00:00:00Z",
        "last_observed_at": "2026-11-04T00:00:01Z",
        "first_received_at": "2026-11-06T00:00:00Z",
        "last_received_at": "2026-11-06T00:00:01Z",
    }
    assert ObservedPeer.model_validate(data).event_count == "2"
    for changed in [
        {"event_count": 0},
        {"event_count": 3},
        {"skew_suspected_count": 3},
        {"service": "invented-application"},
        {"first_observed_at": "2026-11-04T00:00:02Z"},
    ]:
        with pytest.raises(ValidationError):
            ObservedPeer.model_validate({**data, **changed})
