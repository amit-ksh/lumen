"""Packaged reviewed synthetic-PCAP catalog (ADR-0049).

Only packaged, digest-pinned header-only Zeek conn.log outputs are readable. No caller path,
interface, script or uploaded manifest is ever read, and no packet bytes are stored here: the
catalog records the PCAP digest, the generator digest and the pinned Zeek runtime digest.
"""

import hashlib
import json
from functools import lru_cache
from importlib.resources import files
from importlib.resources.abc import Traversable
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from mediguard_contracts.network import (
    Contract,
    Fingerprint,
    RecordKey,
    ZeekConnection,
    parse_connection,
)

MAX_PCAP_RECORDS = 1_000
MAX_LOG_BYTES = 1_048_576
CATALOG_NAME = "catalog.json"
CATALOG_DIRECTORY = "pcap-v1"
CATALOG_ID = r"^pcap-v1-[a-z0-9-]{1,48}$"


class ZeekRuntimePin(Contract):
    image: str = Field(pattern=r"^zeek/zeek:9\.0\.1@sha256:[a-f0-9]{64}$")
    digest: Fingerprint
    profile: Literal["strict-metadata-v1"]
    profile_sha256: Fingerprint

    @model_validator(mode="after")
    def digest_matches_image(self) -> "ZeekRuntimePin":
        if not self.image.endswith("@sha256:" + self.digest):
            raise ValueError("Runtime digest must match the pinned image")
        return self


class GeneratorPin(Contract):
    script: Literal["scripts/synthetic_pcap.py", "scripts/synthetic_pcap_failures.py"]
    sha256: Fingerprint


class ZeekOutput(Contract):
    file: str = Field(pattern=r"^[a-z0-9-]+\.jsonl$", max_length=64)
    sha256: Fingerprint
    status: Literal["native_zeek_9.0.1"]


class PcapEntry(Contract):
    catalog_id: str = Field(pattern=CATALOG_ID)
    dataset: str = Field(pattern=r"^[a-z0-9-]{1,32}$")
    generator: GeneratorPin
    pcap_sha256: Fingerprint
    packet_count: int = Field(strict=True, ge=1, le=64)
    payload_bytes: Literal[0]
    expected_events: int = Field(strict=True, ge=1, le=MAX_PCAP_RECORDS)
    stable_record_keys: tuple[RecordKey, ...] = Field(min_length=1, max_length=MAX_PCAP_RECORDS)
    # None means the capture is reviewed but not yet run through the pinned Zeek image.
    zeek_output: ZeekOutput | None

    @model_validator(mode="after")
    def keys(self) -> "PcapEntry":
        if self.expected_events != len(self.stable_record_keys) or len(
            set(self.stable_record_keys)
        ) != len(self.stable_record_keys):
            raise ValueError("Catalog keys must be unique and match the expected count")
        return self


class PcapCatalog(Contract):
    schema_version: Literal[1]
    runtime: ZeekRuntimePin
    entries: tuple[PcapEntry, ...] = Field(max_length=32)

    @model_validator(mode="after")
    def unique(self) -> "PcapCatalog":
        if len({entry.catalog_id for entry in self.entries}) != len(self.entries):
            raise ValueError("Duplicate catalog id")
        return self


class ApprovedPcap(Contract):
    """Server-derived facts; ``fixture_id`` holds the catalog id in ``source_sessions``."""

    catalog_id: str = Field(pattern=CATALOG_ID)
    fixture_id: RecordKey
    source_type: Literal["zeek"] = "zeek"
    provenance: Literal["reviewed_synthetic_pcap"] = "reviewed_synthetic_pcap"
    manifest_sha256: Fingerprint
    content_sha256: Fingerprint
    pcap_sha256: Fingerprint
    zeek_runtime_digest: Fingerprint
    record_count: int = Field(ge=1, le=MAX_PCAP_RECORDS)
    synthetic_start_at: AwareDatetime
    synthetic_end_at: AwareDatetime


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate catalog key")
        result[key] = value
    return result


def _root() -> Traversable:
    return files("mediguard_contracts").joinpath("fixtures", CATALOG_DIRECTORY)


def parse_catalog(raw: bytes) -> PcapCatalog:
    if len(raw) > 262_144:
        raise ValueError("Catalog exceeds bounds")
    return PcapCatalog.model_validate(json.loads(raw, object_pairs_hook=_unique_pairs))


def checked_pcap(
    catalog: PcapCatalog, entry: PcapEntry, content: bytes
) -> tuple[ApprovedPcap, tuple[ZeekConnection, ...]]:
    """Verify one entry against its conn.log bytes; any drift raises ValueError."""
    if entry.zeek_output is None:
        raise ValueError("Catalog entry has no reviewed Zeek output")
    if len(content) > MAX_LOG_BYTES:
        raise ValueError("Packaged conn.log exceeds bounds")
    content_hash = hashlib.sha256(content).hexdigest()
    if content_hash != entry.zeek_output.sha256:
        raise ValueError("Packaged conn.log does not match the catalog digest")
    lines = content.splitlines()
    if len(lines) != entry.expected_events or not content.endswith(b"\n") or b"\r" in content:
        raise ValueError("conn.log must contain the declared complete LF records")
    records = tuple(parse_connection(line) for line in lines)
    for record in records:
        # Header-only evidence: no application service and no application byte counters.
        if record.service is not None or record.orig_bytes not in {0, None}:
            raise ValueError("Reviewed conn.log claims application observations")
        if record.resp_bytes not in {0, None}:
            raise ValueError("Reviewed conn.log claims application observations")
    identity = {
        "encoding_version": 1,
        "entry": entry.model_dump(mode="json"),
        "runtime_digest": catalog.runtime.digest,
        "content_sha256": content_hash,
    }
    manifest_hash = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()
    approved = ApprovedPcap(
        catalog_id=entry.catalog_id,
        fixture_id=entry.catalog_id,
        manifest_sha256=manifest_hash,
        content_sha256=content_hash,
        pcap_sha256=entry.pcap_sha256,
        zeek_runtime_digest=catalog.runtime.digest,
        record_count=len(records),
        synthetic_start_at=min(record.observed_at for record in records),
        synthetic_end_at=max(record.observed_at for record in records),
    )
    return approved, records


def _read(root: Traversable, name: str, limit: int) -> bytes:
    with root.joinpath(name).open("rb") as handle:
        return handle.read(limit + 1)


@lru_cache(maxsize=1)
def pcap_catalog() -> PcapCatalog:
    return parse_catalog(_read(_root(), CATALOG_NAME, 262_144))


@lru_cache(maxsize=32)
def reviewed_pcap_input(
    catalog_id: str,
) -> tuple[ApprovedPcap, tuple[tuple[str, ZeekConnection], ...]]:
    """Immutable reviewed facts selected by catalog id only."""
    catalog = pcap_catalog()
    for entry in catalog.entries:
        if entry.catalog_id != catalog_id:
            continue
        if entry.zeek_output is None:
            break
        content = _read(_root(), entry.zeek_output.file, MAX_LOG_BYTES)
        approved, records = checked_pcap(catalog, entry, content)
        return approved, tuple(zip(entry.stable_record_keys, records, strict=True))
    raise ValueError("Reviewed PCAP input is unavailable")


def approved_pcaps() -> tuple[ApprovedPcap, ...]:
    """Registrable entries only; entries without a native Zeek run are never offered."""
    catalog = pcap_catalog()
    return tuple(
        reviewed_pcap_input(entry.catalog_id)[0]
        for entry in catalog.entries
        if entry.zeek_output is not None
    )


def clear_caches() -> None:
    pcap_catalog.cache_clear()
    reviewed_pcap_input.cache_clear()
