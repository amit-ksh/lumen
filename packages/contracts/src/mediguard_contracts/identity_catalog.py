"""Packaged reviewed synthetic passive identity fixtures (ADR-0048).

Only these digest-pinned, hand-authored files can be sent by the forwarder's
``--identity-fixture`` mode: no caller path, interface, script or captured log is ever read, and
every MAC carries the synthetic ``02:`` prefix. Real DHCP or ARP traffic is never an input.
"""

import hashlib
import json
from functools import lru_cache
from importlib.resources import files
from typing import Literal

from pydantic import Field

from mediguard_contracts.identity import PassiveIdentityObservation, parse_identity_observation
from mediguard_contracts.network import Contract, Fingerprint

IDENTITY_DIRECTORY = "identity-v1"
IDENTITY_FIXTURE_ID = r"^identity-v1-[a-z0-9-]{1,40}$"
MAX_IDENTITY_FIXTURE_RECORDS = 500
MAX_IDENTITY_FIXTURE_BYTES = 262_144


class IdentityFixtureEntry(Contract):
    fixture_id: str = Field(pattern=IDENTITY_FIXTURE_ID)
    file: str = Field(pattern=r"^[a-z0-9-]+\.jsonl$", max_length=64)
    sha256: Fingerprint
    record_count: int = Field(strict=True, ge=1, le=MAX_IDENTITY_FIXTURE_RECORDS)
    purpose: str = Field(max_length=240)


class IdentityCatalog(Contract):
    schema_version: Literal[1]
    provenance: Literal["hand_authored_synthetic"]
    bound_mac: str = Field(max_length=17)
    bound_address: str = Field(max_length=45)
    fixtures: tuple[IdentityFixtureEntry, ...] = Field(max_length=16)


@lru_cache(maxsize=1)
def identity_catalog() -> IdentityCatalog:
    resource = files("mediguard_contracts").joinpath("fixtures", IDENTITY_DIRECTORY, "catalog.json")
    with resource.open("rb") as handle:
        raw = handle.read(65_537)
    if len(raw) > 65_536:
        raise ValueError("Identity catalog is too large")
    return IdentityCatalog.model_validate(json.loads(raw))


def reviewed_identity_input(
    fixture_id: str,
) -> tuple[IdentityFixtureEntry, tuple[tuple[str, str, PassiveIdentityObservation], ...]]:
    """Return the entry and ``(stable_record_key, raw_line, record)`` rows after digest checks."""
    entry = next(
        (item for item in identity_catalog().fixtures if item.fixture_id == fixture_id), None
    )
    if entry is None:
        raise ValueError("Unknown reviewed identity fixture")
    resource = files("mediguard_contracts").joinpath("fixtures", IDENTITY_DIRECTORY, entry.file)
    with resource.open("rb") as handle:
        raw = handle.read(MAX_IDENTITY_FIXTURE_BYTES + 1)
    if len(raw) > MAX_IDENTITY_FIXTURE_BYTES or hashlib.sha256(raw).hexdigest() != entry.sha256:
        raise ValueError("Reviewed identity fixture digest mismatch")
    lines = raw.decode("utf-8").splitlines()
    if len(lines) != entry.record_count:
        raise ValueError("Reviewed identity fixture count mismatch")
    rows = tuple(
        (f"{entry.fixture_id}-{index:04d}", line, parse_identity_observation(line.encode("utf-8")))
        for index, line in enumerate(lines, start=1)
    )
    return entry, rows
