"""Metadata-only v1 contracts. Untrusted rows cannot select authoritative identity."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    IPvAnyAddress,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

MAX_LINE_BYTES = 16_384
MAX_BATCH_RECORDS = 500
MAX_BODY_BYTES = 1_048_576
MAX_COUNTER = 2**63 - 1
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MAX_TIMESTAMP_US = 253_402_300_799_999_999  # Python/PostgreSQL shared UTC range.

Port = Annotated[int, Field(strict=True, ge=0, le=65_535)]
Counter = Annotated[int, Field(strict=True, ge=0, le=MAX_COUNTER)]
RecordKey = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")]
Fingerprint = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Confidence = Literal["high", "medium", "low", "unknown"]
Transport = Literal["tcp", "udp", "icmp", "unknown"]
_RECORD_KEY = TypeAdapter(RecordKey)


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class ZeekConnection(Contract):
    """Reviewed conn.log fields only; omitted optional observations remain absent."""

    ts: Decimal = Field(ge=0, le=Decimal(MAX_TIMESTAMP_US) / 1_000_000, allow_inf_nan=False)
    uid: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9]+$")
    origin_ip: IPvAnyAddress = Field(alias="id.orig_h")
    origin_port: Port = Field(alias="id.orig_p")
    responder_ip: IPvAnyAddress = Field(alias="id.resp_h")
    responder_port: Port = Field(alias="id.resp_p")
    proto: Transport
    service: str | None = Field(default=None, max_length=128, pattern=r"^[A-Za-z0-9_,.-]+$")
    conn_state: str | None = Field(default=None, max_length=8, pattern=r"^[A-Z0-9]+$")
    duration: Decimal | None = Field(default=None, ge=0, le=31_536_000, allow_inf_nan=False)
    orig_bytes: Counter | None = None
    resp_bytes: Counter | None = None
    orig_pkts: Counter | None = None
    resp_pkts: Counter | None = None
    orig_ip_bytes: Counter | None = None
    resp_ip_bytes: Counter | None = None
    missed_bytes: Counter | None = None
    history: str | None = Field(default=None, max_length=128, pattern=r"^[A-Za-z0-9^_-]+$")
    local_orig: bool | None = Field(default=None, strict=True)
    local_resp: bool | None = Field(default=None, strict=True)
    ip_proto: int | None = Field(default=None, strict=True, ge=0, le=255)

    @field_validator("ts", "duration", mode="before")
    @classmethod
    def decimal_number(cls, value: object) -> Decimal | None:
        # Decode JSON decimals directly; never hash a binary-float timestamp.
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (Decimal, int)):
            raise ValueError("Expected an exact JSON number")
        number = Decimal(value)
        parts = number.as_tuple()
        # Bound encoding work as well as magnitude. Tiny scientific exponents and
        # huge coefficients must not expand into unbounded decimal strings/SQL.
        if not number.is_finite() or len(parts.digits) > 100 or abs(int(parts.exponent)) > 100:
            raise ValueError("Number encoding exceeds bounds")
        return number

    @field_validator("ts")
    @classmethod
    def timestamp_precision(cls, value: Decimal) -> Decimal:
        if exact_shift(value, 6) != exact_shift(value, 6).to_integral_value():
            raise ValueError("Source time exceeds microsecond precision")
        return value

    @property
    def observed_us(self) -> int:
        return int(exact_shift(self.ts, 6))

    @property
    def observed_at(self) -> datetime:
        return EPOCH + timedelta(microseconds=self.observed_us)


class SourceContext(Contract):
    """Internal only: construct after credential + source-session ownership checks."""

    tenant_id: UUID
    sensor_id: UUID
    source_session_id: UUID
    capture_segment_id: UUID
    source_type: Literal["zeek", "fixture"]
    fixture_id: RecordKey | None = None

    @model_validator(mode="after")
    def fixture_provenance(self) -> "SourceContext":
        if (self.source_type == "fixture") != (self.fixture_id is not None):
            raise ValueError("Fixture provenance must match registered source mode")
        return self


class CanonicalEvent(Contract):
    schema_version: Literal[1] = 1
    fingerprint_version: Literal[1] = 1
    id: UUID
    tenant_id: UUID
    source_id: UUID
    source_session_id: UUID
    capture_segment_id: UUID
    source_type: Literal["zeek", "fixture"]
    source_event_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9]+$")
    stable_record_key: RecordKey
    event_fingerprint: Fingerprint
    observed_at: AwareDatetime
    received_at: AwareDatetime
    time_quality: Literal["normal", "skew_suspected"]
    origin_ip: IPvAnyAddress
    origin_port: Port
    responder_ip: IPvAnyAddress
    responder_port: Port
    transport: Transport
    service: str | None = Field(max_length=128, pattern=r"^[A-Za-z0-9_,.-]+$")
    connection_state: str | None = Field(max_length=8, pattern=r"^[A-Z0-9]+$")
    duration_ms: Decimal | None = Field(ge=0, le=31_536_000_000, allow_inf_nan=False)
    origin_bytes: Counter | None
    response_bytes: Counter | None
    origin_packets: Counter | None
    response_packets: Counter | None
    missed_bytes: Counter | None
    fixture_id: RecordKey | None
    device_id: UUID | None = None
    mapping_revision_id: UUID | None = None
    baseline_revision_id: UUID | None = None
    identity_method: Literal["static_ip", "dhcp_lease", "arp_observation", "unresolved"] = (
        "unresolved"
    )
    identity_confidence: Confidence = "unknown"

    @field_validator("observed_at", "received_at")
    @classmethod
    def utc_time(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def identity_consistency(self) -> "CanonicalEvent":
        if self.device_id is None:
            if self.identity_method != "unresolved" or self.identity_confidence != "unknown":
                raise ValueError("Unresolved events cannot claim a device identity")
            if self.mapping_revision_id is not None or self.baseline_revision_id is not None:
                raise ValueError("Unresolved events cannot reference a device configuration")
        elif self.mapping_revision_id is None or self.identity_method == "unresolved":
            raise ValueError("Device identity requires a mapping revision and method")
        return self


class MetadataDecodeError(ValueError):
    """Safe machine-readable rejection; no original row or field values."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def exact_shift(value: Decimal, places: int) -> Decimal:
    """Scale without the ambient Decimal context rounding significant digits."""
    sign, digits, exponent = value.as_tuple()
    return Decimal((sign, digits, int(exponent) + places))


def record_digest(record: ZeekConnection) -> str:
    """Version-one complete facts hash; equivalent decimals/IPs and fresh UIDs agree."""
    values: list[object] = [1]
    for name, value in record.model_dump(exclude={"uid"}).items():
        if isinstance(value, Decimal):
            sign, digits, exponent = value.as_tuple()
            coefficient = "".join(str(digit) for digit in digits).rstrip("0")
            value = (
                [sign, coefficient, int(exponent) + len(digits) - len(coefficient)]
                if coefficient
                else [0, "0", 0]
            )
        elif name in {"origin_ip", "responder_ip"}:
            value = str(value)
        values.append([name, value])
    return hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise MetadataDecodeError("duplicate_json_key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise MetadataDecodeError("nonfinite_number")


def parse_connection(line: bytes) -> ZeekConnection:
    if len(line) > MAX_LINE_BYTES:
        raise MetadataDecodeError("line_too_large")
    try:
        value = json.loads(
            line.decode("utf-8"),
            parse_float=Decimal,
            parse_constant=_reject_constant,
            object_pairs_hook=_unique_object,
        )
        if not isinstance(value, dict):
            raise MetadataDecodeError("expected_object")
        return ZeekConnection.model_validate(value)
    except MetadataDecodeError:
        raise
    except (ValueError, UnicodeError, RecursionError, ValidationError):
        raise MetadataDecodeError("invalid_connection") from None


def normalize_connection(
    record: ZeekConnection,
    context: SourceContext,
    stable_record_key: str,
    *,
    event_id: UUID,
    received_at: datetime,
) -> CanonicalEvent:
    if received_at.tzinfo is None or received_at.utcoffset() is None:
        raise ValueError("Receive time must include timezone")
    # Validate the key before it enters a fingerprint, not just in the returned DTO.
    stable_record_key = _RECORD_KEY.validate_python(stable_record_key, strict=True)
    key = [
        1,
        str(context.tenant_id),
        str(context.sensor_id),
        str(context.source_session_id),
        stable_record_key,
        record.observed_us,
        str(record.origin_ip),
        record.origin_port,
        str(record.responder_ip),
        record.responder_port,
        record.proto,
    ]
    fingerprint = hashlib.sha256(
        json.dumps(key, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    received = received_at.astimezone(UTC)
    quality: Literal["normal", "skew_suspected"] = (
        "skew_suspected"
        if abs(received - record.observed_at) > timedelta(seconds=120)
        else "normal"
    )
    return CanonicalEvent(
        id=event_id,
        tenant_id=context.tenant_id,
        source_id=context.sensor_id,
        source_session_id=context.source_session_id,
        capture_segment_id=context.capture_segment_id,
        source_type=context.source_type,
        source_event_id=record.uid,
        stable_record_key=stable_record_key,
        event_fingerprint=fingerprint,
        observed_at=record.observed_at,
        received_at=received,
        time_quality=quality,
        origin_ip=record.origin_ip,
        origin_port=record.origin_port,
        responder_ip=record.responder_ip,
        responder_port=record.responder_port,
        transport=record.proto,
        service=record.service,
        connection_state=record.conn_state,
        duration_ms=exact_shift(record.duration, 3) if record.duration is not None else None,
        origin_bytes=record.orig_bytes,
        response_bytes=record.resp_bytes,
        origin_packets=record.orig_pkts,
        response_packets=record.resp_pkts,
        missed_bytes=record.missed_bytes,
        fixture_id=context.fixture_id,
    )
