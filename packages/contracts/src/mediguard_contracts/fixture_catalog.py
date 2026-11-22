"""Packaged reviewed inputs only; no caller paths or uploaded manifests are read."""

import hashlib
import json
from functools import lru_cache
from importlib.resources import files
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from mediguard_contracts.network import (
    Contract,
    Fingerprint,
    RecordKey,
    ZeekConnection,
    parse_connection,
)

MAX_FIXTURE_RECORDS = 10_000
MAX_FIXTURE_BYTES = 2_097_152
REVIEWED_MANIFESTS = (
    "metadata-v1/manifest.json",
    "metadata-v1/failures.manifest.json",
    "metadata-v1/window-edges.manifest.json",
    "metadata-v1/failure-ties.manifest.json",
    "metadata-v1/failure-near-misses.manifest.json",
    "metadata-v1/new-peer.manifest.json",
    "metadata-v1/new-port.manifest.json",
    "metadata-v1/unknown-origin.manifest.json",
    "metadata-v1/bucket-boundary.manifest.json",
    "metadata-v1/peer-edges.manifest.json",
    "metadata-v1/capacity-1000.manifest.json",
    "metadata-v1/capacity-volume-1000.manifest.json",
    "metadata-v1/baseline-change.manifest.json",
    "metadata-v1/volume.manifest.json",
)


class FixtureManifest(Contract):
    fixture_id: RecordKey
    source_type: Literal["fixture"]
    provenance: str = Field(min_length=10, max_length=300)
    zeek_version: None
    input: str = Field(pattern=r"^[a-z0-9_-]+\.jsonl$", max_length=100)
    stable_record_keys: tuple[RecordKey, ...] = Field(min_length=1, max_length=MAX_FIXTURE_RECORDS)
    expected_events: int = Field(strict=True, ge=1, le=MAX_FIXTURE_RECORDS)
    contains_payload: Literal[False]

    @model_validator(mode="after")
    def keys(self) -> "FixtureManifest":
        if (
            self.expected_events != len(self.stable_record_keys)
            or len(set(self.stable_record_keys)) != self.expected_events
        ):
            raise ValueError("Fixture keys must be unique and match the expected count")
        return self


class ApprovedFixture(Contract):
    fixture_id: RecordKey
    source_type: Literal["fixture"] = "fixture"
    provenance: Literal["hand_authored_synthetic"] = "hand_authored_synthetic"
    manifest_sha256: Fingerprint
    content_sha256: Fingerprint
    record_count: int = Field(ge=1, le=MAX_FIXTURE_RECORDS)
    synthetic_start_at: AwareDatetime
    synthetic_end_at: AwareDatetime


def _manifest_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate fixture manifest key")
        result[key] = value
    return result


def parse_manifest(raw: bytes) -> FixtureManifest:
    if len(raw) > 262_144:
        raise ValueError("Packaged manifest exceeds bounds")
    return FixtureManifest.model_validate(json.loads(raw, object_pairs_hook=_manifest_object))


def checked_fixture(manifest_bytes: bytes, content: bytes) -> ApprovedFixture:
    if len(content) > MAX_FIXTURE_BYTES:
        raise ValueError("Packaged fixture exceeds bounds")
    manifest = parse_manifest(manifest_bytes)
    lines = content.splitlines()
    if len(lines) != manifest.expected_events or not content.endswith(b"\n") or b"\r" in content:
        raise ValueError("Fixture must contain the declared complete LF records")
    records = [parse_connection(line) for line in lines]
    if any(record.service is not None for record in records):
        raise ValueError("Strict fixture cannot claim observed application service")
    content_hash = hashlib.sha256(content).hexdigest()
    identity = {
        "encoding_version": 1,
        "manifest": manifest.model_dump(mode="json"),
        "content_sha256": content_hash,
    }
    manifest_hash = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()
    return ApprovedFixture(
        fixture_id=manifest.fixture_id,
        manifest_sha256=manifest_hash,
        content_sha256=content_hash,
        record_count=len(records),
        synthetic_start_at=min(record.observed_at for record in records),
        synthetic_end_at=max(record.observed_at for record in records),
    )


@lru_cache(maxsize=1)
def approved_fixtures() -> tuple[ApprovedFixture, ...]:
    root = files("mediguard_contracts").joinpath("fixtures")
    result = []
    for name in REVIEWED_MANIFESTS:
        manifest_path = root.joinpath(name)
        with manifest_path.open("rb") as handle:
            raw = handle.read(262_145)
        manifest = parse_manifest(raw)
        content_path = root.joinpath(name.rsplit("/", 1)[0], manifest.input)
        with content_path.open("rb") as handle:
            content = handle.read(MAX_FIXTURE_BYTES + 1)
        result.append(checked_fixture(raw, content))
    if len(result) > 32 or len({item.fixture_id for item in result}) != len(result):
        raise ValueError("Invalid packaged fixture catalog")
    return tuple(result)


@lru_cache(maxsize=32)
def reviewed_input(
    fixture_id: str,
) -> tuple[ApprovedFixture, tuple[tuple[str, ZeekConnection], ...]]:
    """Immutable reviewed facts, never a caller path or an uploaded manifest."""
    root = files("mediguard_contracts").joinpath("fixtures")
    for name in REVIEWED_MANIFESTS:
        with root.joinpath(name).open("rb") as handle:
            raw = handle.read(262_145)
        manifest = parse_manifest(raw)
        if manifest.fixture_id != fixture_id:
            continue
        with root.joinpath(name.rsplit("/", 1)[0], manifest.input).open("rb") as handle:
            content = handle.read(MAX_FIXTURE_BYTES + 1)
        approved = checked_fixture(raw, content)
        records = tuple(
            zip(
                manifest.stable_record_keys,
                map(parse_connection, content.splitlines()),
                strict=True,
            )
        )
        return approved, records
    raise ValueError("Reviewed input is unavailable")
