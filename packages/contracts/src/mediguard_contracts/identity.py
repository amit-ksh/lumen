"""Synthetic passive identity contracts: DHCP lease and ARP observations (ADR-0048).

Input is reviewed synthetic JSONL only. Zeek's DHCP/ARP analyzers on real traffic and any active
probing stay gated. The allowlist is closed: ``ts``, ``uid``, ``kind``, ``mac``, ``ip``,
``lease_seconds`` (DHCP only) and an optional ``segment`` slug that must match the sensor's own
segment. Hostname, client id, vendor class, FQDN, options and any payload are rejected as unknown
fields. A MAC is accepted only when it is locally administered with the synthetic ``02:`` first
octet, so a real vendor MAC cannot enter this path by accident.
"""

import hashlib
import json
import re
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import Field, IPvAnyAddress, ValidationError, field_validator, model_validator

from mediguard_contracts.network import (
    EPOCH,
    MAX_LINE_BYTES,
    MAX_TIMESTAMP_US,
    Contract,
    MetadataDecodeError,
    _reject_constant,
    _unique_object,
    exact_shift,
)

IDENTITY_FINGERPRINT_VERSION = 1
MIN_LEASE_SECONDS = 60
MAX_LEASE_SECONDS = 604_800
SYNTHETIC_MAC_PATTERN = r"^02(:[0-9a-f]{2}){5}$"
IdentityKind = Literal["dhcp_lease", "arp_observation"]
_MAC_INPUT = re.compile(r"^[0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5}$")
_SEGMENT = re.compile(r"^[a-z][a-z0-9-]{1,62}$")


def normalize_mac(value: str) -> str:
    """Lower-case colon form; only the synthetic locally administered ``02:`` prefix is allowed."""
    if not isinstance(value, str) or not _MAC_INPUT.fullmatch(value):
        raise ValueError("MAC address is malformed")
    mac = value.lower().replace("-", ":")
    if not re.fullmatch(SYNTHETIC_MAC_PATTERN, mac):
        raise ValueError("MAC address must use the synthetic locally administered 02: prefix")
    return mac


class PassiveIdentityObservation(Contract):
    """Reviewed passive identity fields; unknown fields (payload-bearing or not) are rejected."""

    ts: Decimal = Field(ge=0, le=Decimal(MAX_TIMESTAMP_US) / 1_000_000, allow_inf_nan=False)
    uid: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9]+$")
    kind: IdentityKind
    mac: str = Field(min_length=17, max_length=17)
    ip: IPvAnyAddress
    lease_seconds: int | None = Field(default=None, strict=True)
    segment: str | None = Field(default=None, max_length=63)

    @field_validator("ts", mode="before")
    @classmethod
    def decimal_number(cls, value: object) -> Decimal:
        if isinstance(value, bool) or not isinstance(value, (Decimal, int)):
            raise ValueError("Expected an exact JSON number")
        number = Decimal(value)
        parts = number.as_tuple()
        if not number.is_finite() or len(parts.digits) > 100 or abs(int(parts.exponent)) > 100:
            raise ValueError("Number encoding exceeds bounds")
        if exact_shift(number, 6) != exact_shift(number, 6).to_integral_value():
            raise ValueError("Source time exceeds microsecond precision")
        return number

    @field_validator("mac", mode="before")
    @classmethod
    def synthetic_mac(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("MAC address must be a string")
        return normalize_mac(value)

    @field_validator("segment")
    @classmethod
    def segment_slug(cls, value: str | None) -> str | None:
        if value is not None and not _SEGMENT.fullmatch(value):
            raise ValueError("Segment must be a capture segment slug")
        return value

    @model_validator(mode="after")
    def kind_shape(self) -> "PassiveIdentityObservation":
        if self.kind == "dhcp_lease":
            if self.lease_seconds is None or not (
                MIN_LEASE_SECONDS <= self.lease_seconds <= MAX_LEASE_SECONDS
            ):
                raise ValueError("A DHCP lease needs lease_seconds between 60 and 604800")
        elif self.lease_seconds is not None:
            raise ValueError("lease_seconds is only valid for a DHCP lease")
        if self.ip.is_unspecified or self.ip.is_multicast:
            raise ValueError("Address must be a unicast host address")
        return self

    @property
    def observed_us(self) -> int:
        return int(exact_shift(self.ts, 6))

    @property
    def observed_at(self) -> datetime:
        return EPOCH + timedelta(microseconds=self.observed_us)


def parse_identity_observation(line: bytes) -> PassiveIdentityObservation:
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
        return PassiveIdentityObservation.model_validate(value)
    except MetadataDecodeError:
        raise
    except (ValueError, UnicodeError, RecursionError, ValidationError):
        raise MetadataDecodeError("invalid_identity_observation") from None


def _decimal_parts(value: Decimal) -> list[object]:
    sign, digits, exponent = value.as_tuple()
    coefficient = "".join(str(digit) for digit in digits).rstrip("0")
    if not coefficient:
        return [0, "0", 0]
    return [sign, coefficient, int(exponent) + len(digits) - len(coefficient)]


def identity_record_digest(record: PassiveIdentityObservation) -> str:
    """Complete-facts digest (excluding the source uid): a changed fact under one key conflicts."""
    values: list[object] = [
        IDENTITY_FINGERPRINT_VERSION,
        _decimal_parts(record.ts),
        record.kind,
        record.mac,
        str(record.ip),
        record.lease_seconds,
        record.segment,
    ]
    return hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


def identity_fingerprint(
    record: PassiveIdentityObservation,
    *,
    tenant_id: object,
    sensor_id: object,
    stable_record_key: str,
) -> str:
    """Version-one idempotency fingerprint. Server-derived tenant and sensor, never the body's."""
    key = [
        IDENTITY_FINGERPRINT_VERSION,
        "identity",
        str(tenant_id),
        str(sensor_id),
        stable_record_key,
        record.observed_us,
        record.kind,
        record.mac,
        str(record.ip),
    ]
    return hashlib.sha256(
        json.dumps(key, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
