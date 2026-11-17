"""MG-083 v1: bounded canonical metadata to pinned OCSF 1.6.0 / ECS 9.2.0 JSON."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal, NotRequired, TypedDict

from mediguard_contracts.network import EPOCH, CanonicalEvent, SourceContext, exact_shift
from pydantic import ValidationError

MAX_ADAPTER_BYTES = 16_384
_COUNTERS = (
    "origin_bytes",
    "response_bytes",
    "origin_packets",
    "response_packets",
    "missed_bytes",
)
_FACT_FIELDS = {
    "schema_version",
    "fingerprint_version",
    "id",
    "tenant_id",
    "source_id",
    "source_session_id",
    "capture_segment_id",
    "source_type",
    "source_event_id",
    "stable_record_key",
    "event_fingerprint",
    "observed_at",
    "received_at",
    "time_quality",
    "origin_ip",
    "origin_port",
    "responder_ip",
    "responder_port",
    "transport",
    "service",
    "connection_state",
    "duration_ms",
    "origin_bytes",
    "response_bytes",
    "origin_packets",
    "response_packets",
    "missed_bytes",
    "fixture_id",
    "device_id",
    "mapping_revision_id",
    "baseline_revision_id",
    "identity_method",
    "identity_confidence",
}


class _Ocsf(TypedDict):
    activity_id: Literal[6]
    category_uid: Literal[4]
    class_uid: Literal[4001]
    type_uid: Literal[400106]
    severity_id: Literal[0]
    time: int
    metadata: dict[str, object]
    src_endpoint: dict[str, object]
    dst_endpoint: dict[str, object]
    connection_info: dict[str, object]
    unmapped: dict[str, object]
    traffic: NotRequired[dict[str, int]]
    duration: NotRequired[int]


_Ecs = TypedDict(
    "_Ecs",
    {
        "@timestamp": str,
        "ecs": dict[str, str],
        "event": dict[str, object],
        "source": dict[str, object],
        "destination": dict[str, object],
        "observer": dict[str, str],
        "MediGuard": dict[str, object],
        "network": NotRequired[dict[str, str]],
    },
)


class AdapterError(ValueError):
    """Fixed rejection code, never an input value or original body."""


def _validated(
    event: CanonicalEvent, source: SourceContext
) -> tuple[CanonicalEvent, SourceContext]:
    if type(event) is not CanonicalEvent or type(source) is not SourceContext:
        raise AdapterError("invalid_metadata")
    if set(event.__dict__) != set(CanonicalEvent.model_fields) or set(source.__dict__) != set(
        SourceContext.model_fields
    ):
        raise AdapterError("invalid_metadata")
    duration = event.duration_ms
    if duration is not None and (
        not isinstance(duration, Decimal)
        or not duration.is_finite()
        or len(duration.as_tuple().digits) > 120
        or abs(int(duration.as_tuple().exponent)) > 120
    ):
        raise AdapterError("invalid_metadata")
    try:
        # Revalidate model_copy/model_construct callers before encoding any selected facts.
        event = CanonicalEvent.model_validate(event.model_dump(warnings=False), strict=True)
        source = SourceContext.model_validate(source.model_dump(warnings=False), strict=True)
    except (ValidationError, ValueError, OverflowError):
        raise AdapterError("invalid_metadata") from None
    if (
        event.source_type != "fixture"
        or source.source_type != "fixture"
        or event.service is not None
        or "%" in str(event.origin_ip)
        or "%" in str(event.responder_ip)
    ):
        raise AdapterError("invalid_metadata")
    if (
        event.tenant_id != source.tenant_id
        or event.source_id != source.sensor_id
        or event.source_session_id != source.source_session_id
        or event.capture_segment_id != source.capture_segment_id
        or event.fixture_id != source.fixture_id
    ):
        raise AdapterError("source_mismatch")
    return event, source


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _facts(event: CanonicalEvent, source: SourceContext) -> dict[str, object]:
    result: dict[str, object] = event.model_dump(mode="json", include=_FACT_FIELDS)
    result.update(
        adapter_version=1,
        data_scope="synthetic_lab",
        tenant_id=str(source.tenant_id),
        source_id=str(source.sensor_id),
        observed_at=_iso(event.observed_at),
        received_at=_iso(event.received_at),
        duration_ms=format(event.duration_ms, "f") if event.duration_ms is not None else None,
        severity=None,
        evidence_confidence=None,
    )
    for name in _COUNTERS:
        value = getattr(event, name)
        result[name] = str(value) if value is not None else None
    return result


def _duration(value: Decimal | None, places: int) -> int | None:
    if value is None:
        return None
    scaled = exact_shift(value, places)
    return int(scaled) if scaled == scaled.to_integral_value() else None


def _endpoints(event: CanonicalEvent) -> tuple[dict[str, object], dict[str, object]]:
    origin: dict[str, object] = {"ip": str(event.origin_ip)}
    responder: dict[str, object] = {"ip": str(event.responder_ip)}
    # Zeek ICMP pseudo-ports are not endpoint ports; unknown transport cannot establish them.
    if event.transport in {"tcp", "udp"}:
        origin["port"] = event.origin_port
        responder["port"] = event.responder_port
    return origin, responder


def _encode(document: _Ocsf | _Ecs) -> bytes:
    encoded = json.dumps(
        document, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    if len(encoded) > MAX_ADAPTER_BYTES:
        raise AdapterError("metadata_too_large")
    return encoded


def to_ocsf(event: CanonicalEvent, *, source: SourceContext) -> bytes:
    """Encode one already-authorized canonical record; perform no IO or delivery."""
    event, source = _validated(event, source)
    delta = event.observed_at - EPOCH
    observed_us = (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds
    origin, responder = _endpoints(event)
    connection: dict[str, object] = {"direction_id": 0}
    if event.transport in {"tcp", "udp"}:
        connection["protocol_name"] = event.transport
    document: _Ocsf = {
        "activity_id": 6,
        "category_uid": 4,
        "class_uid": 4001,
        "type_uid": 400106,
        "severity_id": 0,
        "time": observed_us // 1000,
        "metadata": {
            "version": "1.6.0",
            "product": {"name": "MediGuard"},
            "uid": str(event.id),
            "tenant_uid": str(source.tenant_id),
            "original_time": _iso(event.observed_at),
        },
        "src_endpoint": origin,
        "dst_endpoint": responder,
        "connection_info": connection,
        "unmapped": {"mediguard": _facts(event, source)},
    }
    traffic = {
        target: value
        for target, value in (
            ("bytes_out", event.origin_bytes),
            ("bytes_in", event.response_bytes),
            ("packets_out", event.origin_packets),
            ("packets_in", event.response_packets),
            ("bytes_missed", event.missed_bytes),
        )
        if value is not None
    }
    if traffic:
        document["traffic"] = traffic
    duration = _duration(event.duration_ms, 0)
    if duration is not None:
        document["duration"] = duration
    return _encode(document)


def to_ecs(event: CanonicalEvent, *, source: SourceContext) -> bytes:
    """Encode selected ECS fields with an exact, closed MediGuard metadata namespace."""
    event, source = _validated(event, source)
    origin, responder = _endpoints(event)
    for endpoint, byte_count, packet_count in (
        (origin, event.origin_bytes, event.origin_packets),
        (responder, event.response_bytes, event.response_packets),
    ):
        if byte_count is not None:
            endpoint["bytes"] = byte_count
        if packet_count is not None:
            endpoint["packets"] = packet_count
    info: dict[str, object] = {
        "id": str(event.id),
        "kind": "event",
        "category": ["network"],
        "type": ["connection"],
        "created": _iso(event.received_at),
    }
    duration = _duration(event.duration_ms, 6)
    if duration is not None:
        info["duration"] = duration
    document: _Ecs = {
        "@timestamp": _iso(event.observed_at),
        "ecs": {"version": "9.2.0"},
        "event": info,
        "source": origin,
        "destination": responder,
        "observer": {"type": "sensor"},
        "MediGuard": _facts(event, source),
    }
    if event.transport in {"tcp", "udp"}:
        document["network"] = {"transport": event.transport}
    return _encode(document)
