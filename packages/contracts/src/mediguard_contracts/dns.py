"""Synthetic DNS enrichment contracts (ADR-0047). Allowlisted fields only; no payload.

Input is dns.log-shaped JSONL from reviewed synthetic fixtures. Zeek's own DNS analyzer stays
gated. A name is accepted only when it ends in a reserved, non-resolvable label (``.test``,
``.example``, ``.invalid``; ``in-addr.arpa``/``ip6.arpa`` for PTR), so real browsing or customer
names cannot enter this path by accident. The conn-log contracts in ``network.py`` and the
CanonicalEvent id/fingerprint are deliberately untouched.
"""

import hashlib
import json
import re
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import (
    Field,
    IPvAnyAddress,
    ValidationError,
    field_validator,
    model_validator,
)

from mediguard_contracts.network import (
    EPOCH,
    MAX_LINE_BYTES,
    MAX_TIMESTAMP_US,
    Contract,
    MetadataDecodeError,
    Port,
    _reject_constant,
    _unique_object,
    exact_shift,
)

DNS_FINGERPRINT_VERSION = 1
MAX_QUERY_LENGTH = 253
MAX_ANSWERS = 8
RESERVED_TLDS = ("test", "example", "invalid")
REVERSE_SUFFIXES = ("in-addr.arpa", "ip6.arpa")
QTypeName = Literal["A", "AAAA", "CNAME", "PTR", "SRV"]
RCodeName = Literal["NOERROR", "FORMERR", "SERVFAIL", "NXDOMAIN", "NOTIMP", "REFUSED"]
DnsTransport = Literal["tcp", "udp"]
_LABEL = re.compile(r"^[a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?$")


def normalize_name(value: str) -> str:
    """Lower-case, strip one trailing dot, IDNA-encode non-ASCII and validate label syntax."""
    if not isinstance(value, str) or not value or len(value) > MAX_QUERY_LENGTH * 4:
        raise ValueError("Name is empty or too long")
    if any(ord(char) < 0x21 or ord(char) == 0x7F for char in value):
        raise ValueError("Name contains control or whitespace characters")
    name = value[:-1] if value.endswith(".") else value
    if not name.isascii():
        try:
            name = name.encode("idna").decode("ascii")
        except UnicodeError:
            raise ValueError("Name is not valid IDNA") from None
    name = name.lower()
    if not name or len(name) > MAX_QUERY_LENGTH:
        raise ValueError("Name exceeds 253 characters")
    labels = name.split(".")
    if not all(_LABEL.fullmatch(label) for label in labels):
        raise ValueError("Name contains an invalid label")
    return name


def is_reserved(name: str, *, reverse_allowed: bool) -> bool:
    """Reserved-label guard on an already normalized name."""
    last = name.rsplit(".", 1)[-1]
    if last in RESERVED_TLDS:
        return True
    return reverse_allowed and any(name == s or name.endswith("." + s) for s in REVERSE_SUFFIXES)


def normalize_domain_suffix(value: str) -> str:
    """Approved-domain baseline entry: a normalized reserved suffix, never a bare TLD."""
    name = normalize_name(value)
    if "." not in name and name not in RESERVED_TLDS:
        raise ValueError("Domain suffix must end in a reserved label")
    if not is_reserved(name, reverse_allowed=True):
        raise ValueError("Domain suffix must end in a reserved label")
    return name


def suffix_matches(query: str, approved: str) -> bool:
    """Label-boundary suffix match on normalized names; ``evilcorp.x`` never matches ``corp.x``."""
    return query == approved or query.endswith("." + approved)


class ZeekDnsQuery(Contract):
    """Reviewed dns.log field allowlist; unknown fields (payload-bearing or not) are rejected."""

    ts: Decimal = Field(ge=0, le=Decimal(MAX_TIMESTAMP_US) / 1_000_000, allow_inf_nan=False)
    uid: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9]+$")
    origin_ip: IPvAnyAddress = Field(alias="id.orig_h")
    responder_ip: IPvAnyAddress = Field(alias="id.resp_h")
    responder_port: Port = Field(alias="id.resp_p")
    proto: DnsTransport
    query: str = Field(min_length=1, max_length=MAX_QUERY_LENGTH * 4)
    qtype_name: QTypeName
    rcode_name: RCodeName | None = None
    answers: tuple[IPvAnyAddress, ...] = Field(default=(), max_length=MAX_ANSWERS)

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

    @field_validator("answers", mode="before")
    @classmethod
    def ip_literals_only(cls, value: object) -> object:
        # Strings only: no CNAME targets, TXT data or other free text may ride in answers.
        if not isinstance(value, (list, tuple)) or not all(isinstance(i, str) for i in value):
            raise ValueError("Answers must be IP literals")
        return value

    @model_validator(mode="after")
    def synthetic_reserved_name(self) -> "ZeekDnsQuery":
        name = normalize_name(self.query)
        if not is_reserved(name, reverse_allowed=self.qtype_name == "PTR"):
            raise ValueError("Query name must end in a reserved label")
        return self

    @property
    def normalized_query(self) -> str:
        return normalize_name(self.query)

    @property
    def observed_us(self) -> int:
        return int(exact_shift(self.ts, 6))

    @property
    def observed_at(self) -> datetime:
        return EPOCH + timedelta(microseconds=self.observed_us)


def parse_dns_query(line: bytes) -> ZeekDnsQuery:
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
        return ZeekDnsQuery.model_validate(value)
    except MetadataDecodeError:
        raise
    except (ValueError, UnicodeError, RecursionError, ValidationError):
        raise MetadataDecodeError("invalid_dns_query") from None


def _decimal_parts(value: Decimal) -> list[object]:
    sign, digits, exponent = value.as_tuple()
    coefficient = "".join(str(digit) for digit in digits).rstrip("0")
    if not coefficient:
        return [0, "0", 0]
    return [sign, coefficient, int(exponent) + len(digits) - len(coefficient)]


def dns_record_digest(record: ZeekDnsQuery) -> str:
    """Complete-facts digest (excluding the source uid): a changed fact under one key conflicts."""
    values: list[object] = [
        DNS_FINGERPRINT_VERSION,
        _decimal_parts(record.ts),
        str(record.origin_ip),
        str(record.responder_ip),
        record.responder_port,
        record.proto,
        record.normalized_query,
        record.qtype_name,
        record.rcode_name,
        sorted(str(answer) for answer in record.answers),
    ]
    return hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


def dns_fingerprint(
    record: ZeekDnsQuery, *, tenant_id: object, sensor_id: object, stable_record_key: str
) -> str:
    """Version-one idempotency fingerprint. Server-derived tenant and sensor, never the body's."""
    key = [
        DNS_FINGERPRINT_VERSION,
        "dns",
        str(tenant_id),
        str(sensor_id),
        stable_record_key,
        record.observed_us,
        str(record.origin_ip),
        str(record.responder_ip),
        record.responder_port,
        record.proto,
        record.normalized_query,
    ]
    return hashlib.sha256(
        json.dumps(key, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
