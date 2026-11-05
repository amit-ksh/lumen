import json
import subprocess

import pytest

from scripts import synthetic_pcap, zeek_verify


def test_fixed_generator_has_only_header_bytes_and_reproducible_inputs():
    assert len(synthetic_pcap.header_capture()) == 444
    assert len(synthetic_pcap.header_matrix_capture()) == 1178
    assert synthetic_pcap.header_capture() == synthetic_pcap.header_capture()
    assert synthetic_pcap.checksum(bytes.fromhex("0800000000010001")) == 0xF7FD


def test_actual_native_metadata_fixture_has_expected_header_counts_and_optional_absence():
    rows = zeek_verify.records((zeek_verify.FIXTURES / "matrix.jsonl").read_bytes(), 7)
    assert {row.proto for row in rows} == {"tcp", "udp", "icmp"}
    assert sum(row.orig_pkts for row in rows) == 13
    assert sum(row.resp_pkts for row in rows) == 4
    assert all(row.service is None for row in rows)
    assert all(row.orig_bytes is None for row in rows if row.proto != "tcp")
    assert next(row for row in rows if row.origin_ip.version == 6).orig_ip_bytes == 48
    manifest = json.loads((zeek_verify.FIXTURES / "manifest.json").read_text())
    for key in ["header", "matrix"]:
        content = (
            synthetic_pcap.header_capture()
            if key == "header"
            else synthetic_pcap.header_matrix_capture()
        )
        assert manifest["datasets"][key]["input_sha256"] == zeek_verify.digest(content)
        assert manifest["datasets"][key]["output_sha256"] == zeek_verify.digest(
            (zeek_verify.FIXTURES / (key + ".jsonl")).read_bytes()
        )


@pytest.mark.parametrize("body", [b'{"payload":"untrusted"}', b"{}", b'{"ts":NaN}'])
def test_output_validation_rejects_unreviewed_or_malformed_rows(body):
    with pytest.raises(ValueError):
        zeek_verify.records(body, 1)


def test_incomplete_or_broadened_inventory_cannot_satisfy_verification():
    with pytest.raises(ValueError):
        zeek_verify.inventory("MG_STREAM|Conn::LOG\nMG_PROFILE|strict-metadata-v1|9.0.1", [])
    with pytest.raises(ValueError):
        zeek_verify.inventory("unexpected diagnostic row", [])


def test_cleanup_never_removes_a_foreign_named_container(tmp_path, monkeypatch):
    calls = []

    def fake(args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "not-the-owned-label", "")

    monkeypatch.setattr(zeek_verify, "docker", fake)
    with pytest.raises(zeek_verify.CleanupUnverified):
        zeek_verify.container(zeek_verify.runtime(), tmp_path, input_file=None)
    assert not any(args[:2] == ["container", "rm"] for args in calls)


def test_timeout_cleanup_uses_only_the_exact_owned_label(tmp_path, monkeypatch):
    calls = []
    token = None

    def fake(args, **kwargs):
        nonlocal token
        calls.append(args)
        if args[0] == "run":
            token = args[args.index("--label") + 1].split("=", 1)[1]
            raise subprocess.TimeoutExpired("docker", 90)
        if args[:2] == ["container", "inspect"]:
            return subprocess.CompletedProcess(args, 0, token, "")
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(zeek_verify, "docker", fake)
    with pytest.raises(subprocess.TimeoutExpired):
        zeek_verify.container(zeek_verify.runtime(), tmp_path, input_file=None)
    assert calls[-1] == ["container", "rm", "--force", "mg-zeek-" + token]
