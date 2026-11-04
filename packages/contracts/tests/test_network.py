import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from mediguard_contracts.network import (
    MAX_LINE_BYTES,
    MetadataDecodeError,
    SourceContext,
    normalize_connection,
    parse_connection,
)

FIXTURE = Path(__file__).resolve().parents[3] / "data/fixtures/metadata-v1/normal.jsonl"


def context(**changes: object) -> SourceContext:
    fields: dict[str, object] = {
        "tenant_id": UUID(int=1),
        "sensor_id": UUID(int=2),
        "source_session_id": UUID(int=3),
        "capture_segment_id": UUID(int=4),
        "source_type": "fixture",
        "fixture_id": "synthetic-001",
    }
    fields.update(changes)
    return SourceContext.model_validate(fields)


def test_FR007_exact_source_time_and_nullable_observations() -> None:
    record = parse_connection(FIXTURE.read_bytes())
    assert record.ts == Decimal("1793860200.123456")
    event = normalize_connection(
        record,
        context(),
        "normal-001",
        event_id=uuid4(),
        received_at=datetime(2026, 11, 5, 6, 30, 2, tzinfo=UTC),
    )
    assert event.observed_at == datetime(2026, 11, 5, 6, 30, 0, 123456, tzinfo=UTC)
    assert event.observed_at != event.received_at
    assert event.duration_ms == Decimal("125.000")
    assert event.service is None
    assert event.device_id is None
    assert event.identity_confidence == "unknown"
    assert event.time_quality == "normal"


def test_FR006_fingerprint_survives_uid_replay_and_receive_time_changes() -> None:
    raw = FIXTURE.read_bytes()
    original = parse_connection(raw)
    replay = parse_connection(raw.replace(b"SyntheticC001", b"AnotherUID002"))
    received = original.observed_at
    first = normalize_connection(
        original, context(), "normal-001", event_id=uuid4(), received_at=received
    )
    second = normalize_connection(
        replay, context(), "normal-001", event_id=uuid4(), received_at=received + timedelta(days=1)
    )
    assert first.event_fingerprint == second.event_fingerprint
    assert first.source_event_id != second.source_event_id
    assert second.time_quality == "skew_suspected"


@pytest.mark.parametrize("field", ["tenant_id", "sensor_id", "source_session_id"])
def test_fingerprint_scopes_authenticated_source(field: str) -> None:
    record = parse_connection(FIXTURE.read_bytes())
    common = {"event_id": uuid4(), "received_at": record.observed_at}
    a = normalize_connection(record, context(), "normal-001", **common)
    b = normalize_connection(record, context(**{field: uuid4()}), "normal-001", **common)
    assert a.event_fingerprint != b.event_fingerprint


@pytest.mark.parametrize(
    "age,expected",
    [(120, "normal"), (121, "skew_suspected"), (-120, "normal"), (-121, "skew_suspected")],
)
def test_clock_skew_boundary_preserves_source(age: int, expected: str) -> None:
    record = parse_connection(FIXTURE.read_bytes())
    event = normalize_connection(
        record,
        context(),
        "normal-001",
        event_id=uuid4(),
        received_at=record.observed_at + timedelta(seconds=age),
    )
    assert event.observed_at == record.observed_at
    assert event.time_quality == expected


@pytest.mark.parametrize(
    "extra",
    [
        b'"tenant_id":"spoofed"',
        b'"sensor_id":"spoofed"',
        b'"device_id":"spoofed"',
        b'"payload":"sensitive-sentinel"',
        b'"packet_bytes":"sensitive-sentinel"',
        b'"unknown_extension":"sensitive-sentinel"',
    ],
)
def test_TH001_NFR003_untrusted_identity_and_nonallowlisted_fields_rejected(extra: bytes) -> None:
    raw = FIXTURE.read_bytes().strip()[:-1] + b"," + extra + b"}"
    with pytest.raises(MetadataDecodeError, match="^invalid_connection$") as error:
        parse_connection(raw)
    assert "sensitive-sentinel" not in str(error.value)
    assert "spoofed" not in str(error.value)


@pytest.mark.parametrize(
    "old,new",
    [
        (b'"id.orig_p":49152', b'"id.orig_p":65536'),
        (b'"id.orig_p":49152', b'"id.orig_p":true'),
        (b'"id.orig_p":49152', b'"id.orig_p":"443"'),
        (b'"orig_pkts":3', b'"orig_pkts":-1'),
        (b'"orig_pkts":3', b'"orig_pkts":9223372036854775808'),
        (b'"duration":0.125', b'"duration":-0.1'),
        (b'"ts":1793860200.123456', b'"ts":1793860200.1234567'),
        (b'"ts":1793860200.123456', b'"ts":"1793860200.123456"'),
        (b'"ts":1793860200.123456', b'"ts":253402300800'),
        (b"192.0.2.11", b"not-an-ip"),
    ],
)
def test_NFR002_bad_metadata_rejected(old: bytes, new: bytes) -> None:
    with pytest.raises(MetadataDecodeError):
        parse_connection(FIXTURE.read_bytes().replace(old, new))


@pytest.mark.parametrize(
    "raw,code",
    [
        (b'{"ts":1,"ts":2}', "duplicate_json_key"),
        (b'{"ts":NaN}', "nonfinite_number"),
        (b'{"ts":Infinity}', "nonfinite_number"),
        (b"[]", "expected_object"),
        (b"\xff", "invalid_connection"),
        (b" " * (MAX_LINE_BYTES + 1), "line_too_large"),
    ],
)
def test_NFR002_json_bounds_and_safe_rejections(raw: bytes, code: str) -> None:
    with pytest.raises(MetadataDecodeError) as error:
        parse_connection(raw)
    assert error.value.code == code


def test_FR020_fixture_provenance_and_no_payload() -> None:
    manifest = json.loads((FIXTURE.parent / "manifest.json").read_text())
    assert manifest["source_type"] == "fixture"
    assert manifest["zeek_version"] is None
    assert manifest["contains_payload"] is False
    schema = parse_connection(FIXTURE.read_bytes()).model_json_schema(by_alias=True)
    assert schema["additionalProperties"] is False
    assert "payload" not in schema["properties"]
