import hashlib
import json
import os
from pathlib import Path

import pytest
from lumen_api.sources.service import tap_record_key
from lumen_forwarder.errors import ForwarderError
from lumen_forwarder.qnx_tap import load_tap, tap_key

PCAP = hashlib.sha256(b"synthetic sanitized lab tap").hexdigest()
TAP_ID = PCAP[:16]
IMAGE = "zeek/zeek:9.0.1@sha256:" + "a" * 64


def line(index, port=5683, **extra):
    record = {
        "ts": 1793860200 + index,
        "uid": f"CQnx{index:04d}",
        "id.orig_h": "10.0.2.15",
        "id.orig_p": 40000 + index,
        "id.resp_h": "10.0.2.2",
        "id.resp_p": port,
        "proto": "udp",
        "conn_state": "S0",
        "orig_bytes": 1200,  # header-derived size: accepted for this kind only
        "orig_ip_bytes": 1900,
        "orig_pkts": 25,
        **extra,
    }
    return json.dumps(record, separators=(",", ":")) + "\n"


def make(root: Path, lines=None, **manifest_changes) -> Path:
    lines = lines if lines is not None else [line(0), line(1, 5999)]
    directory = root / "data" / "generated" / "qnx-tap" / TAP_ID
    directory.mkdir(parents=True)
    (directory / "connections.jsonl").write_text("".join(lines), encoding="utf-8", newline="")
    manifest = {
        "source": "qnx-lab-tap",
        "lab_only": True,
        "profile": "strict-metadata-v1",
        "zeek_image": IMAGE,
        "pcap_sha256": PCAP,
        "packet_count": 75,
        "payload_bytes": 0,
        "connection_count": len(lines),
        **manifest_changes,
    }
    (directory / "import.json").write_text(json.dumps(manifest), encoding="utf-8")
    return directory


def code(root, tap_id=TAP_ID):
    with pytest.raises(ForwarderError) as raised:
        load_tap(root, tap_id)
    return raised.value.code


def test_valid_import_accepts_header_derived_byte_counters_and_binds_exact_facts(tmp_path):
    make(tmp_path)
    tap = load_tap(tmp_path, TAP_ID)
    assert tap.fixture_id == "qnx-tap-" + TAP_ID and tap.record_count == 2
    body = tap.registration.model_dump(mode="json")
    assert body["input_kind"] == "qnx_lab_tap" and body["payload_bytes"] == 0
    assert body["zeek_runtime_digest"] == "a" * 64 and body["packet_count"] == 75
    assert not {"tenant_id", "sensor_id"} & set(body)  # identity comes from the credential
    assert tap.synthetic_start_at.timestamp() == 1793860200
    assert tap.synthetic_end_at.timestamp() == 1793860201
    assert [key for key, _ in tap.expected] == [tap_key(PCAP, 0), tap_key(PCAP, 1)]
    assert all(record.orig_bytes == 1200 for _, record in tap.expected)
    assert tap_key(PCAP, 7) == tap_record_key(PCAP, 7)  # forwarder and server agree on keys


@pytest.mark.parametrize(
    "tap_id", ["", "../qnx-tap", "ABCDEF0123456789", "0123456789abcde", "x" * 16, "a" * 17, "a/b"]
)
def test_only_a_well_formed_id_is_accepted_never_a_path(tmp_path, tap_id):
    make(tmp_path)
    assert code(tmp_path, tap_id) == "invalid_qnx_tap_id"


def test_missing_import_is_unavailable(tmp_path):
    assert code(tmp_path) == "qnx_tap_unavailable"


@pytest.mark.parametrize(
    "change",
    [
        {"source": "reviewed-pcap"},
        {"lab_only": False},
        {"payload_bytes": 1},
        {"payload_bytes": False},
        {"payload_bytes": 0.0},
        {"pcap_sha256": "b" * 64},  # not the directory's digest
        {"pcap_sha256": "nothex"},
        {"packet_count": 0},
        {"zeek_image": "zeek/zeek:9.0.1"},
        {"connection_count": 5},
    ],
)
def test_manifest_mismatch_is_refused_before_any_request(tmp_path, change):
    make(tmp_path, **change)
    assert code(tmp_path) == "qnx_tap_manifest_mismatch"


@pytest.mark.parametrize(
    "lines",
    [
        [],
        ["not json\n"],
        [line(0) + line(1)[:-1]],  # unterminated final record
        [line(0, service="dns")],  # application observation
        [line(0, unreviewed_field=1)],
    ],
)
def test_bad_connection_records_are_refused(tmp_path, lines):
    make(tmp_path, lines=lines)
    assert code(tmp_path) in {"qnx_tap_manifest_mismatch", "qnx_tap_unavailable"}


def test_symlinked_import_is_refused(tmp_path):
    real = tmp_path / "elsewhere"
    directory = make(real)
    link = tmp_path / "data" / "generated" / "qnx-tap"
    link.parent.mkdir(parents=True)
    try:
        os.symlink(directory.parent, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    assert code(tmp_path) == "qnx_tap_unavailable"


def test_replay_of_the_same_import_has_identical_keys_and_registration(tmp_path):
    make(tmp_path)
    first, second = load_tap(tmp_path, TAP_ID), load_tap(tmp_path, TAP_ID)
    assert first.registration == second.registration
    assert [key for key, _ in first.expected] == [key for key, _ in second.expected]
