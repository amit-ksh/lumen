"""ADR-0065 point 4: the lab importer accepts only sanitized lab-tap captures + manifest."""

import json
import struct
from pathlib import Path

import pytest

from scripts import qnx_tap_import, qnx_tap_sanitize, zeek_verify
from scripts.synthetic_pcap import ethernet, ipv4, udp

PAYLOAD = b"LUMEN-SIM-SYNTH x"


def make_pair(tmp_path: Path, **overrides: object) -> Path:
    segment = udp(5000, 5683, "10.0.2.15", "10.0.2.2")
    segment = segment[:4] + struct.pack("!H", 8 + len(PAYLOAD)) + segment[6:] + PAYLOAD
    frame = ethernet(ipv4(segment, 17, "10.0.2.15", "10.0.2.2"))
    raw = struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
    raw += struct.pack("<IIII", 1_700_000_000, 0, len(frame), len(frame)) + frame
    raw_path = tmp_path / "raw" / "a.pcap"
    raw_path.parent.mkdir(parents=True)
    raw_path.write_bytes(raw)
    pcap, manifest_path = qnx_tap_sanitize.sanitize_file(raw_path, tmp_path / "out")
    if overrides:
        manifest = json.loads(manifest_path.read_text()) | overrides
        manifest_path.write_text(json.dumps(manifest))
    return pcap


def refusal(pcap: Path) -> str:
    with pytest.raises(qnx_tap_import.Refusal) as caught:
        qnx_tap_import.load_manifest(pcap)
    return caught.value.code


def test_valid_pair_is_accepted(tmp_path: Path) -> None:
    manifest = qnx_tap_import.load_manifest(make_pair(tmp_path))
    assert manifest["source"] == "qnx-lab-tap" and manifest["payload_bytes"] == 0


def test_manifest_guards(tmp_path: Path) -> None:
    assert refusal(make_pair(tmp_path / "1", source="other")) == (
        "manifest_does_not_match_lab_tap_capture"
    )
    assert refusal(make_pair(tmp_path / "2", payload_bytes=1)) == (
        "manifest_does_not_match_lab_tap_capture"
    )
    assert refusal(make_pair(tmp_path / "3", sha256="0" * 64)) == (
        "manifest_does_not_match_lab_tap_capture"
    )
    assert refusal(make_pair(tmp_path / "4", clock_offset_seconds=-1800)) == (
        "invalid_clock_offset_evidence"
    )


def test_missing_manifest_and_wrong_name_and_unsanitized_bytes(tmp_path: Path) -> None:
    pcap = make_pair(tmp_path / "a")
    pcap.with_name("a.sanitized.manifest.json").unlink()
    assert refusal(pcap) == "manifest_required"
    other = tmp_path / "plain.pcap"
    other.write_bytes(b"x")
    assert refusal(other) == "sanitized_pcap_required"


def test_manifest_cannot_vouch_for_a_capture_with_payload(tmp_path: Path) -> None:
    pcap = make_pair(tmp_path)
    original = pcap.read_bytes()
    # Re-append the payload to the one record (incl_len raised) and fix the digest in the manifest.
    frame = original[24 + 16 :] + PAYLOAD
    tampered = original[:24] + struct.pack("<IIII", 1_700_000_000, 0, len(frame), len(frame))
    tampered += frame
    pcap.write_bytes(tampered)
    manifest_path = pcap.with_name("a.sanitized.manifest.json")
    manifest = json.loads(manifest_path.read_text())
    manifest["sha256"] = zeek_verify.digest(tampered)
    manifest_path.write_text(json.dumps(manifest))
    assert refusal(pcap) == "payload_bytes_present"
