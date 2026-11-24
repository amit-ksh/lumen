"""Packaged reviewed synthetic DNS fixtures (ADR-0047).

Only these digest-pinned, hand-authored dns.log-shaped files can be sent by the forwarder's
``--dns-fixture`` mode: no caller path, interface, script or captured log is ever read, and every
query name ends in a reserved label. Real DNS traffic is never an input.
"""

import hashlib
import json
from functools import lru_cache
from importlib.resources import files
from typing import Literal

from pydantic import Field

from mediguard_contracts.dns import ZeekDnsQuery, parse_dns_query
from mediguard_contracts.network import Contract, Fingerprint

DNS_DIRECTORY = "dns-v1"
DNS_FIXTURE_ID = r"^dns-v1-[a-z0-9-]{1,48}$"
MAX_DNS_FIXTURE_RECORDS = 500
MAX_DNS_FIXTURE_BYTES = 262_144


class DnsFixtureEntry(Contract):
    fixture_id: str = Field(pattern=DNS_FIXTURE_ID)
    file: str = Field(pattern=r"^[a-z0-9-]+\.jsonl$", max_length=64)
    sha256: Fingerprint
    record_count: int = Field(strict=True, ge=1, le=MAX_DNS_FIXTURE_RECORDS)
    purpose: str = Field(max_length=240)


class DnsCatalog(Contract):
    schema_version: Literal[1]
    provenance: Literal["hand_authored_synthetic"]
    origin_address: str = Field(max_length=45)
    approved_suffix: str = Field(max_length=253)
    fixtures: tuple[DnsFixtureEntry, ...] = Field(max_length=16)


@lru_cache(maxsize=1)
def dns_catalog() -> DnsCatalog:
    resource = files("mediguard_contracts").joinpath("fixtures", DNS_DIRECTORY, "catalog.json")
    with resource.open("rb") as handle:
        raw = handle.read(65_537)
    if len(raw) > 65_536:
        raise ValueError("DNS catalog is too large")
    return DnsCatalog.model_validate(json.loads(raw))


def reviewed_dns_input(
    fixture_id: str,
) -> tuple[DnsFixtureEntry, tuple[tuple[str, str, ZeekDnsQuery], ...]]:
    """Return the entry and ``(stable_record_key, raw_line, record)`` rows after digest checks."""
    entry = next((item for item in dns_catalog().fixtures if item.fixture_id == fixture_id), None)
    if entry is None:
        raise ValueError("Unknown reviewed DNS fixture")
    resource = files("mediguard_contracts").joinpath("fixtures", DNS_DIRECTORY, entry.file)
    with resource.open("rb") as handle:
        raw = handle.read(MAX_DNS_FIXTURE_BYTES + 1)
    if len(raw) > MAX_DNS_FIXTURE_BYTES or hashlib.sha256(raw).hexdigest() != entry.sha256:
        raise ValueError("Reviewed DNS fixture digest mismatch")
    lines = raw.decode("utf-8").splitlines()
    if len(lines) != entry.record_count:
        raise ValueError("Reviewed DNS fixture count mismatch")
    rows = tuple(
        (f"{entry.fixture_id}-{index:04d}", line, parse_dns_query(line.encode("utf-8")))
        for index, line in enumerate(lines, start=1)
    )
    return entry, rows
