"""MG-083: offline schema and fact preservation using reviewed synthetic metadata."""

import gzip
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
import yaml
from jsonschema import Draft7Validator
from jsonschema import ValidationError as SchemaValidationError
from mediguard_api.adapters import network as adapter_module
from mediguard_api.adapters.network import AdapterError, to_ecs, to_ocsf
from mediguard_contracts.fixture_catalog import approved_fixtures, reviewed_input
from mediguard_contracts.network import (
    MAX_COUNTER,
    CanonicalEvent,
    SourceContext,
    normalize_connection,
    parse_connection,
)

SCHEMAS = Path(__file__).with_name("schemas")
NORMAL_FIXTURE = "metadata-v1-normal"
CONVERT = (to_ocsf, to_ecs)


def source(**changes: Any) -> SourceContext:
    values = dict(
        tenant_id=UUID(int=1),
        sensor_id=UUID(int=2),
        source_session_id=UUID(int=3),
        capture_segment_id=UUID(int=4),
        source_type="fixture",
        fixture_id=NORMAL_FIXTURE,
    )
    return SourceContext.model_validate(values | changes)


def event(**changes: Any) -> CanonicalEvent:
    _, rows = reviewed_input(NORMAL_FIXTURE)
    key, record = rows[0]
    original = normalize_connection(
        record,
        source(),
        key,
        event_id=UUID(int=5),
        received_at=datetime(2026, 11, 5, 6, 30, 2, 654321, tzinfo=UTC),
    )
    return CanonicalEvent.model_validate(original.model_dump() | changes)


def facts(document: dict[str, Any]) -> dict[str, Any]:
    return document["MediGuard"] if "MediGuard" in document else document["unmapped"]["mediguard"]


@lru_cache
def official(name: str) -> Any:
    pins = yaml.safe_load((SCHEMAS / "sources.yml").read_bytes())
    data = gzip.decompress((SCHEMAS / (name + ".gz")).read_bytes())
    assert hashlib.sha256(data).hexdigest() == pins[name]["sha256"]
    return json.loads(data) if name.endswith("json") else yaml.safe_load(data)


@lru_cache
def ocsf_validator() -> Draft7Validator:
    schema = official("ocsf-network-1.6.0.json")
    Draft7Validator.check_schema(schema)
    return Draft7Validator(schema)


def validate_ocsf(document: dict[str, Any]) -> None:
    ocsf_validator().validate(document)
    assert document["metadata"]["version"] == "1.6.0"
    assert document["type_uid"] == document["class_uid"] * 100 + document["activity_id"]


def validate_ecs(document: dict[str, Any]) -> None:
    """ECS publishes field types/enums, not an event-level JSON Schema."""
    schema = official("ecs-flat-9.2.0.yml")

    def fields(value: dict[str, Any], prefix: str = "") -> None:
        for name, item in value.items():
            key = prefix + name
            if key == "MediGuard":
                continue
            if isinstance(item, dict):
                fields(item, key + ".")
                continue
            spec = schema[key]
            kind = spec["type"]
            values = item if isinstance(item, list) else [item]
            for part in values:
                if kind == "long":
                    assert type(part) is int and -(2**63) <= part <= MAX_COUNTER
                elif kind == "ip":
                    assert isinstance(part, str) and str(ip_address(part)) == part
                elif kind == "date":
                    assert isinstance(part, str) and part.endswith("Z")
                    assert datetime.fromisoformat(part).utcoffset() == timedelta(0)
                else:
                    assert kind == "keyword" and isinstance(part, str)
                if spec.get("allowed_values"):
                    assert part in {entry["name"] for entry in spec["allowed_values"]}

    fields(document)
    assert document["ecs"]["version"] == "9.2.0"
    assert document["event"]["kind"] == "event"
    assert document["event"]["category"] == ["network"]
    assert document["event"]["type"] == ["connection"]


@pytest.mark.parametrize("convert,validate", [(to_ocsf, validate_ocsf), (to_ecs, validate_ecs)])
def test_pinned_official_schema_mapping(convert: Any, validate: Any) -> None:
    original = event(origin_bytes=MAX_COUNTER, response_bytes=7, response_packets=None)
    output = convert(original, source=source())
    assert output == convert(original, source=source())
    assert len(output) <= 16384
    document = json.loads(output)
    validate(document)
    kept = facts(document)
    assert kept["adapter_version"] == 1
    assert kept["data_scope"] == "synthetic_lab"
    assert kept["origin_bytes"] == str(MAX_COUNTER)
    assert kept["response_packets"] is None
    assert kept["observed_at"] == "2026-11-05T06:30:00.123456Z"
    assert kept["received_at"] == "2026-11-05T06:30:02.654321Z"
    assert kept["duration_ms"] == "125"
    assert kept["tenant_id"] == str(source().tenant_id)
    assert kept["source_id"] == str(source().sensor_id)
    assert kept["severity"] is None and kept["evidence_confidence"] is None
    assert kept["identity_confidence"] == "unknown"
    assert kept["event_fingerprint"] == original.event_fingerprint
    assert "payload" not in kept and "credential_id" not in kept
    assert set(kept) == set(CanonicalEvent.model_fields) | {
        "adapter_version",
        "data_scope",
        "severity",
        "evidence_confidence",
    }


def test_ocsf_traffic_and_semantics() -> None:
    document = json.loads(to_ocsf(event(origin_bytes=13, response_bytes=29), source=source()))
    assert document["activity_id"] == 6 and document["type_uid"] == 400106
    assert document["severity_id"] == 0
    assert document["time"] == 1793860200123
    assert document["metadata"]["original_time"] == "2026-11-05T06:30:00.123456Z"
    assert document["traffic"]["bytes_out"] == 13
    assert document["traffic"]["bytes_in"] == 29
    assert "bytes" not in document["traffic"]
    assert document["connection_info"] == {"direction_id": 0, "protocol_name": "tcp"}
    assert "processed_time" not in document["metadata"]
    assert (
        not {"status_id", "is_alert", "disposition_id", "app_name", "confidence_id"}
        & document.keys()
    )


def test_ecs_direction_and_semantics() -> None:
    document = json.loads(to_ecs(event(origin_bytes=13, response_bytes=29), source=source()))
    assert document["source"]["bytes"] == 13
    assert document["destination"]["bytes"] == 29
    assert document["@timestamp"] == "2026-11-05T06:30:00.123456Z"
    assert document["event"]["created"] == "2026-11-05T06:30:02.654321Z"
    assert document["event"]["duration"] == 125000000
    assert document["network"] == {"transport": "tcp"}
    assert document["observer"]["type"] == "sensor"
    assert not {"severity", "outcome", "ingested", "original"} & document["event"].keys()
    assert not {"process", "file", "user", "host", "service", "tls", "dns", "url"} & document.keys()


@pytest.mark.parametrize("convert,validate", [(to_ocsf, validate_ocsf), (to_ecs, validate_ecs)])
@pytest.mark.parametrize("address", ["192.0.2.11", "2001:db8::11"])
@pytest.mark.parametrize("transport", ["tcp", "udp", "icmp", "unknown"])
def test_address_port_zero_null_and_unknown(
    convert: Any, validate: Any, address: str, transport: str
) -> None:
    original = event(
        origin_ip=address,
        responder_ip=address,
        origin_port=0,
        responder_port=0,
        transport=transport,
        service=None,
        connection_state=None,
        duration_ms=None,
        origin_bytes=None,
        response_bytes=None,
        origin_packets=None,
        response_packets=None,
        missed_bytes=None,
    )
    document = json.loads(convert(original, source=source()))
    validate(document)
    kept = facts(document)
    assert kept["origin_port"] == 0 and kept["responder_port"] == 0
    assert kept["service"] is None and kept["connection_state"] is None
    assert kept["duration_ms"] is None and kept["origin_bytes"] is None
    expected_endpoint: dict[str, Any] = {"ip": address}
    if transport in {"tcp", "udp"}:
        expected_endpoint["port"] = 0
    if convert is to_ocsf:
        assert document["src_endpoint"] == expected_endpoint
        assert "traffic" not in document and "duration" not in document
        assert document["connection_info"] == (
            {"direction_id": 0}
            if transport in {"icmp", "unknown"}
            else {"direction_id": 0, "protocol_name": transport}
        )
    else:
        assert document["source"] == expected_endpoint
        assert "duration" not in document["event"]
        assert ("network" not in document) == (transport in {"icmp", "unknown"})


@pytest.mark.parametrize("convert", CONVERT)
def test_distinct_identity_and_unknown_evidence(convert: Any) -> None:
    original = event(
        device_id=UUID(int=7),
        mapping_revision_id=UUID(int=8),
        baseline_revision_id=UUID(int=9),
        identity_method="static_ip",
        identity_confidence="high",
    )
    document = json.loads(convert(original, source=source()))
    kept = facts(document)
    assert kept["device_id"] == str(UUID(int=7))
    assert kept["identity_confidence"] == "high"
    assert kept["evidence_confidence"] is None and kept["severity"] is None


@pytest.mark.parametrize("convert", CONVERT)
@pytest.mark.parametrize(
    "field", ["tenant_id", "sensor_id", "source_session_id", "capture_segment_id", "fixture_id"]
)
def test_context_mismatch_rejected_without_echo(convert: Any, field: str) -> None:
    changed = "another-fixture" if field == "fixture_id" else UUID(int=90)
    with pytest.raises(AdapterError, match="^source_mismatch$"):
        convert(event(), source=source(**{field: changed}))


@pytest.mark.parametrize("convert", CONVERT)
@pytest.mark.parametrize("bad", [None, {}, b"{}", b"{" * 20000, "untrusted\u2028</script>"])
def test_no_untrusted_body_or_orm_input(convert: Any, bad: Any) -> None:
    with pytest.raises(AdapterError, match="^invalid_metadata$"):
        convert(bad, source=source())


@pytest.mark.parametrize("convert", CONVERT)
@pytest.mark.parametrize(
    "field,value",
    [
        ("source_event_id", "\u653b\u6483</script>"),
        ("source_event_id", "x" * 20000),
        ("stable_record_key", "bad\nname"),
        ("origin_port", True),
        ("origin_port", 65536),
        ("origin_bytes", MAX_COUNTER + 1),
        ("origin_bytes", -1),
        ("origin_bytes", 1.5),
        ("origin_bytes", True),
        ("origin_bytes", "17"),
        ("origin_ip", "fe80::1%untrusted-zone"),
        ("duration_ms", Decimal("NaN")),
        ("duration_ms", Decimal("1e-1000000")),
        ("duration_ms", 1.1),
        ("observed_at", datetime(2026, 11, 5)),
        ("transport", "https"),
        ("service", "https"),
        ("payload", "\u653b\u6483</script>"),
    ],
)
def test_bypassed_invalid_or_unapproved_metadata(convert: Any, field: str, value: Any) -> None:
    original = event().model_copy(update={field: value})
    with pytest.raises(AdapterError, match="^invalid_metadata$"):
        convert(original, source=source())


@pytest.mark.parametrize("convert", CONVERT)
def test_unsupported_live_source_and_unvalidated_context(convert: Any) -> None:
    live = source(source_type="zeek", fixture_id=None)
    with pytest.raises(AdapterError, match="^invalid_metadata$"):
        convert(event(source_type="zeek", fixture_id=None), source=live)
    with pytest.raises(AdapterError, match="^invalid_metadata$"):
        convert(event(), source={"tenant_id": "forged"})


@pytest.mark.parametrize(
    "duration,ocsf,ecs",
    [
        ("0", 0, 0),
        ("125.000", 125, 125000000),
        ("1.000001", None, 1000001),
        ("0.0000001", None, None),
        ("31536000000", 31536000000, 31536000000000000),
        ("0.123456789012345678901234567890123456789", None, None),
    ],
)
def test_duration_precision_without_decimal_context_rounding(
    duration: str, ocsf: int | None, ecs: int | None
) -> None:
    original = event(duration_ms=Decimal(duration))
    with localcontext() as context:
        context.prec = 3
        first = json.loads(to_ocsf(original, source=source()))
        second = json.loads(to_ecs(original, source=source()))
    assert first.get("duration") == ocsf
    assert second["event"].get("duration") == ecs
    assert facts(first)["duration_ms"] == duration
    assert facts(second)["duration_ms"] == duration


@pytest.mark.parametrize("convert", CONVERT)
def test_utc_offsets_and_full_timestamp_range(convert: Any) -> None:
    observed = datetime(9999, 12, 31, 23, 59, 59, 999999, tzinfo=UTC)
    received = datetime(
        2026, 11, 5, 12, 0, 2, 654321, tzinfo=timezone(timedelta(hours=5, minutes=30))
    )
    document = json.loads(
        convert(event(observed_at=observed, received_at=received), source=source())
    )
    assert facts(document)["observed_at"] == "9999-12-31T23:59:59.999999Z"
    assert facts(document)["received_at"] == "2026-11-05T06:30:02.654321Z"
    if convert is to_ocsf:
        assert document["time"] == 253402300799999


@pytest.mark.parametrize("convert,validate", [(to_ocsf, validate_ocsf), (to_ecs, validate_ecs)])
def test_all_reviewed_catalog_records(convert: Any, validate: Any) -> None:
    # The package manifest is the reviewed input authority; test every packaged row.
    for manifest in approved_fixtures():
        _, records = reviewed_input(manifest.fixture_id)
        for key, record in records:
            original = normalize_connection(
                record,
                source(fixture_id=manifest.fixture_id),
                key,
                event_id=UUID(int=5),
                received_at=record.observed_at,
            )
            validate(json.loads(convert(original, source=source(fixture_id=manifest.fixture_id))))


def test_validators_reject_wrong_standard_fields() -> None:
    first = json.loads(to_ocsf(event(), source=source()))
    first["severity_id"] = 87
    with pytest.raises(SchemaValidationError):
        validate_ocsf(first)
    second = json.loads(to_ecs(event(), source=source()))
    second["source"]["bytes"] = "7"
    with pytest.raises(AssertionError):
        validate_ecs(second)


@pytest.mark.parametrize("convert", CONVERT)
def test_output_bound_is_atomic(convert: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    size = len(convert(event(), source=source()))
    monkeypatch.setattr("mediguard_api.adapters.network.MAX_ADAPTER_BYTES", size)
    assert len(convert(event(), source=source())) == size
    monkeypatch.setattr("mediguard_api.adapters.network.MAX_ADAPTER_BYTES", size - 1)
    with pytest.raises(AdapterError, match="^metadata_too_large$"):
        convert(event(), source=source())


@pytest.mark.parametrize("convert", CONVERT)
def test_validation_never_warns_or_echoes_untrusted_values(convert: Any) -> None:
    import warnings

    with warnings.catch_warnings(record=True) as captured:
        with pytest.raises(AdapterError, match="^invalid_metadata$"):
            convert(event().model_copy(update={"origin_bytes": 1.5}), source=source())
    assert not captured


@pytest.mark.parametrize("convert", CONVERT)
@pytest.mark.parametrize("count", [0, 2**53 + 1, MAX_COUNTER])
def test_all_counters_round_trip_exactly(convert: Any, count: int) -> None:
    counters = {
        name: count
        for name in (
            "origin_bytes",
            "response_bytes",
            "origin_packets",
            "response_packets",
            "missed_bytes",
        )
    }
    original = event(**counters, duration_ms=Decimal("0.000000000000000000123456789"))
    kept = facts(json.loads(convert(original, source=source())))
    restored = {name: kept[name] for name in CanonicalEvent.model_fields}
    for name in counters:
        assert kept[name] == str(count)
        restored[name] = int(kept[name])
    assert CanonicalEvent.model_validate(restored) == original


@pytest.mark.parametrize("convert", CONVERT)
@pytest.mark.parametrize(
    "observed,expected_ms",
    [
        (datetime(1970, 1, 1, tzinfo=UTC), 0),
        (datetime(1, 1, 1, tzinfo=UTC), -62135596800000),
    ],
)
def test_zero_and_negative_epoch_are_exact(
    convert: Any, observed: datetime, expected_ms: int
) -> None:
    document = json.loads(convert(event(observed_at=observed), source=source()))
    assert datetime.fromisoformat(facts(document)["observed_at"]) == observed
    if convert is to_ocsf:
        assert document["time"] == expected_ms


def icmp_event(address: str, origin: int, response: int) -> CanonicalEvent:
    # Reviewed hand-authored boundary metadata, never packet content or a live source.
    row = {
        "ts": 1793860200,
        "uid": "SyntheticAdapterIcmp001",
        "id.orig_h": address,
        "id.orig_p": origin,
        "id.resp_h": address,
        "id.resp_p": response,
        "proto": "icmp",
    }
    return normalize_connection(
        parse_connection(json.dumps(row).encode()),
        source(),
        "icmp-boundary-001",
        event_id=UUID(int=5),
        received_at=datetime(2026, 11, 5, 6, 30, 2, tzinfo=UTC),
    )


@pytest.mark.parametrize("convert,validate", [(to_ocsf, validate_ocsf), (to_ecs, validate_ecs)])
@pytest.mark.parametrize(
    "address,origin,response",
    [
        ("192.0.2.11", 8, 0),
        ("2001:db8::11", 128, 129),
    ],
)
def test_zeek_icmp_values_are_not_target_endpoint_ports(
    convert: Any,
    validate: Any,
    address: str,
    origin: int,
    response: int,
) -> None:
    document = json.loads(convert(icmp_event(address, origin, response), source=source()))
    validate(document)
    kept = facts(document)
    assert (kept["origin_port"], kept["responder_port"]) == (origin, response)
    endpoints = (
        ("src_endpoint", "dst_endpoint") if convert is to_ocsf else ("source", "destination")
    )
    assert all("port" not in document[name] for name in endpoints)


@pytest.mark.parametrize("convert", CONVERT)
def test_zeek_icmp_label_does_not_claim_exact_ipv6_iana_protocol(convert: Any) -> None:
    document = json.loads(convert(icmp_event("2001:db8::11", 128, 129), source=source()))
    assert facts(document)["transport"] == "icmp"
    if convert is to_ocsf:
        assert "protocol_name" not in document["connection_info"]
    else:
        assert "network" not in document


@pytest.mark.parametrize("convert", CONVERT)
def test_unknown_transport_does_not_establish_endpoint_port_semantics(convert: Any) -> None:
    document = json.loads(convert(event(transport="unknown"), source=source()))
    kept = facts(document)
    assert (kept["origin_port"], kept["responder_port"]) == (49152, 443)
    endpoints = (
        ("src_endpoint", "dst_endpoint") if convert is to_ocsf else ("source", "destination")
    )
    assert all("port" not in document[name] for name in endpoints)


def test_installed_pipeline_in_isolated_process(tmp_path: Path) -> None:
    program = """
import json
from datetime import timedelta
from uuid import UUID
from mediguard_contracts.fixture_catalog import approved_fixtures, reviewed_input
from mediguard_contracts.network import SourceContext, normalize_connection
from mediguard_api.adapters import network

fixture = approved_fixtures()[0]
_, rows = reviewed_input(fixture.fixture_id)
key, record = rows[0]
source = SourceContext(
    tenant_id=UUID(int=1), sensor_id=UUID(int=2), source_session_id=UUID(int=3),
    capture_segment_id=UUID(int=4), source_type="fixture", fixture_id=fixture.fixture_id,
)
event = normalize_connection(
    record, source, key, event_id=UUID(int=5),
    received_at=record.observed_at + timedelta(seconds=2, microseconds=654321),
)
documents = {}
rejections = []
for name, convert in (("ocsf", network.to_ocsf), ("ecs", network.to_ecs)):
    documents[name] = json.loads(convert(event, source=source))
    for invalid in ({"tenant_id": str(source.tenant_id)}, b"{" * 20000):
        try:
            convert(invalid, source=source)
        except network.AdapterError as error:
            rejections.append(str(error))
        else:
            raise AssertionError("Untyped input must not enter the adapter")
    try:
        convert(event.model_copy(update={"tenant_id": UUID(int=90)}), source=source)
    except network.AdapterError as error:
        rejections.append(str(error))
    else:
        raise AssertionError("Event-body identity must not select authority")
print(json.dumps({"documents": documents, "rejections": rejections,
                  "module": network.__file__}, ensure_ascii=True))
"""
    system_root = os.environ.get("SystemRoot") if os.name == "nt" else None
    # Copy only the OS path, never the host environment or provider configuration.
    environment = {"SystemRoot": system_root} if system_root else {}
    result = subprocess.run(
        [sys.executable, "-I", "-c", program],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )
    assert result.stderr == "" and len(result.stdout.encode("utf-8")) <= 65536
    outcome = json.loads(result.stdout)
    assert Path(outcome["module"]).resolve() == Path(adapter_module.__file__).resolve()
    first, second = outcome["documents"]["ocsf"], outcome["documents"]["ecs"]
    validate_ocsf(first)
    validate_ecs(second)
    assert facts(first) == facts(second)
    kept = facts(first)
    assert kept["tenant_id"] == str(UUID(int=1)) and kept["source_id"] == str(UUID(int=2))
    assert kept["observed_at"] == "2026-11-05T06:30:00.123456Z"
    assert kept["received_at"] == "2026-11-05T06:30:02.777777Z"
    assert kept["origin_bytes"] == "0" and kept["duration_ms"] == "125"
    assert outcome["rejections"] == ["invalid_metadata", "invalid_metadata", "source_mismatch"] * 2
