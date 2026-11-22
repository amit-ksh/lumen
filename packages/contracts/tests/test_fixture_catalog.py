import hashlib
import json
from pathlib import Path

import pytest
from mediguard_contracts.fixture_catalog import (
    REVIEWED_MANIFESTS,
    approved_fixtures,
    checked_fixture,
    parse_manifest,
    reviewed_input,
)
from mediguard_contracts.network import MetadataDecodeError
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "data/fixtures/metadata-v1"
PACKAGED = Path(__file__).resolve().parents[1] / "src/mediguard_contracts/fixtures/metadata-v1"


def test_every_reviewed_scenario_has_identical_packaged_bytes_and_verified_identity():
    descriptors = {item.fixture_id: item for item in approved_fixtures()}
    for path in REVIEWED_MANIFESTS:
        name = path.rsplit("/", 1)[1]
        manifest = (FIXTURE / name).read_bytes()
        assert manifest == (PACKAGED / name).read_bytes()
        parsed = parse_manifest(manifest)
        content = (FIXTURE / parsed.input).read_bytes()
        assert content == (PACKAGED / parsed.input).read_bytes()
        assert checked_fixture(manifest, content) == descriptors[parsed.fixture_id]


def test_duplicate_or_oversized_manifest_fails_before_input_loading() -> None:
    with pytest.raises(ValueError):
        parse_manifest(b'{"fixture_id":"first","fixture_id":"second"}')
    with pytest.raises(ValueError):
        parse_manifest(b" " * 262_145)


def test_reviewed_catalog_pins_exact_preserved_input_and_clock() -> None:
    for name in ["manifest.json", "normal.jsonl"]:
        assert (FIXTURE / name).read_bytes() == (PACKAGED / name).read_bytes()
    original = (FIXTURE / "normal.jsonl").read_bytes()
    descriptor = approved_fixtures()[0]
    assert {item.fixture_id for item in approved_fixtures()} == {
        "metadata-v1-normal",
        "metadata-v1-failures",
        "metadata-v1-window-edges",
        "metadata-v1-failure-ties",
        "metadata-v1-failure-near-misses",
        "metadata-v1-new-peer",
        "metadata-v1-new-port",
        "metadata-v1-unknown-origin",
        "metadata-v1-bucket-boundary",
        "metadata-v1-peer-edges",
        "metadata-v1-capacity-1000",
        "metadata-v1-capacity-volume-1000",
        "metadata-v1-baseline-change",
        "metadata-v1-volume",
    }
    assert descriptor.record_count == 1 and descriptor.provenance == "hand_authored_synthetic"
    assert descriptor.content_sha256 == hashlib.sha256(original).hexdigest()
    assert descriptor.synthetic_start_at == descriptor.synthetic_end_at
    assert descriptor.synthetic_start_at.isoformat() == "2026-11-05T06:30:00.123456+00:00"
    manifest = json.loads((FIXTURE / "manifest.json").read_bytes())
    identity = {
        "encoding_version": 1,
        "manifest": manifest,
        "content_sha256": descriptor.content_sha256,
    }
    assert (
        descriptor.manifest_sha256
        == hashlib.sha256(
            json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        ).hexdigest()
    )
    assert checked_fixture(json.dumps(manifest, indent=4).encode(), original) == descriptor


@pytest.mark.parametrize(
    "change", ["keys", "count", "duplicate", "path", "payload", "version", "extension"]
)
def test_bad_manifest_cannot_enter_catalog(change: str) -> None:
    manifest = json.loads((FIXTURE / "manifest.json").read_bytes())
    if change == "keys":
        manifest["stable_record_keys"] = []
    elif change == "count":
        manifest["expected_events"] = 2
    elif change == "duplicate":
        manifest["stable_record_keys"] = ["same", "same"]
        manifest["expected_events"] = 2
    elif change == "path":
        manifest["input"] = "../private.jsonl"
    elif change == "payload":
        manifest["contains_payload"] = True
    elif change == "version":
        manifest["zeek_version"] = "unverified"
    else:
        manifest["packet_bytes"] = "untrusted"
    with pytest.raises((ValueError, ValidationError)):
        checked_fixture(json.dumps(manifest).encode(), (FIXTURE / "normal.jsonl").read_bytes())


@pytest.mark.parametrize(
    "change", ["partial", "crlf", "extra", "application", "oversized", "row_extension"]
)
def test_invalid_packaged_metadata_is_rejected(change: str) -> None:
    content = (FIXTURE / "normal.jsonl").read_bytes()
    if change == "partial":
        content = content.rstrip(b"\n")
    elif change == "crlf":
        content = content.replace(b"\n", b"\r\n")
    elif change == "extra":
        content += content
    elif change == "oversized":
        content = b" " * 2_097_153
    else:
        content = content.replace(
            b'"proto":"tcp"',
            b'"proto":"tcp","service":"http"'
            if change == "application"
            else b'"proto":"tcp","payload":"untrusted"',
        )
    with pytest.raises((ValueError, MetadataDecodeError)):
        checked_fixture((FIXTURE / "manifest.json").read_bytes(), content)


def test_baseline_change_fixture_pins_both_sides_of_an_ordinary_approval():
    descriptor, rows = reviewed_input("metadata-v1-baseline-change")
    assert descriptor.record_count == 2 and descriptor.source_type == "fixture"
    assert descriptor.synthetic_start_at.isoformat() == "2026-11-05T12:00:00+00:00"
    assert descriptor.synthetic_end_at.isoformat() == "2026-11-05T12:00:01+00:00"
    assert [key for key, _ in rows] == ["baseline-before", "baseline-after"]
    assert all(str(row.origin_ip) == "192.0.2.11" for _, row in rows)
    assert all(str(row.responder_ip) == "198.51.100.21" for _, row in rows)
    assert all(row.responder_port == 443 and row.conn_state == "SF" for _, row in rows)
    assert all(row.service is None and row.orig_bytes == row.resp_bytes == 0 for _, row in rows)


def test_reviewed_volume_input_preserves_exact_threshold_and_unknown_boundaries():
    descriptor, records = reviewed_input("metadata-v1-volume")
    facts = dict(records)
    assert descriptor.record_count == 7
    totals = {
        key: value.orig_bytes + value.resp_bytes
        for key, value in facts.items()
        if value.orig_bytes is not None and value.resp_bytes is not None
    }
    assert [totals[key] for key in ("volume-001", "volume-002", "volume-003", "volume-004")] == [
        0,
        499,
        500,
        501,
    ]
    assert totals["volume-006"] == 2**64 - 2
    assert facts["volume-005"].orig_bytes is None
    assert str(facts["volume-007"].origin_ip) == "192.0.2.99"
    for name in ("volume.jsonl", "volume.manifest.json"):
        assert (FIXTURE / name).read_bytes() == (PACKAGED / name).read_bytes()


def test_reviewed_capacity_volume_distribution_preserves_legacy_topology():
    descriptor, rows = reviewed_input("metadata-v1-capacity-volume-1000")
    original, legacy = reviewed_input("metadata-v1-capacity-1000")
    assert descriptor.record_count == len(rows) == 1000
    assert descriptor.synthetic_start_at == original.synthetic_start_at
    assert descriptor.synthetic_end_at == original.synthetic_end_at
    assert [key for key, _ in rows] == [f"capacity-volume-{index:04d}" for index in range(1, 1001)]
    known = [
        row.orig_bytes + row.resp_bytes
        for _, row in rows
        if row.orig_bytes is not None and row.resp_bytes is not None
    ]
    assert len(known) == 900
    assert known.count(0) == 600
    assert known.count(500) == known.count(501) == known.count(2**64 - 2) == 100
    assert sum(row.orig_bytes is None for _, row in rows) == 100
    for (_, row), (_, previous) in zip(rows, legacy, strict=True):
        assert (
            row.origin_ip,
            row.responder_ip,
            row.responder_port,
            row.proto,
            row.conn_state,
            row.observed_at,
        ) == (
            previous.origin_ip,
            previous.responder_ip,
            previous.responder_port,
            previous.proto,
            previous.conn_state,
            previous.observed_at,
        )
