"""ADR-0065 point 4: the lab-tap sanitizer strips payload and refuses what it cannot parse."""

import hashlib
import json
import struct
from ipaddress import ip_address
from pathlib import Path

import pytest

from scripts import qnx_tap_sanitize as sanitize
from scripts.synthetic_pcap import checksum, ethernet, ipv4, tcp, udp

SECRET = b"LUMEN-SIM-SYNTH payload-that-must-not-survive"
ORIGIN, RESPONDER = "10.0.2.15", "10.0.2.2"
LLDP = b"\x01" * 12 + b"\x88\xcc" + b"\0" * 30


def record(frame: bytes, *, at: int = 1_700_000_000, orig: int | None = None) -> bytes:
    return struct.pack("<IIII", at, 5, len(frame), len(frame) if orig is None else orig) + frame


def capture(*records: bytes, magic: int = 0xA1B2C3D4, linktype: int = 1) -> bytes:
    return struct.pack("<IHHIIII", magic, 2, 4, 0, 0, 65535, linktype) + b"".join(records)


def tcp_frame(payload: bytes = b"", options: bytes = b"") -> bytes:
    header = bytearray(tcp(49152, 5683, 1, 1, 24, ORIGIN, RESPONDER))
    header[12] = (5 + len(options) // 4) << 4
    segment = bytes(header) + options + payload
    return ethernet(ipv4(segment, 6, ORIGIN, RESPONDER))


def udp_frame(payload: bytes = SECRET) -> bytes:
    header = udp(5000, 5683, ORIGIN, RESPONDER)
    header = header[:4] + struct.pack("!H", 8 + len(payload)) + header[6:]
    return ethernet(ipv4(header + payload, 17, ORIGIN, RESPONDER))


def icmp_frame(payload: bytes = SECRET) -> bytes:
    echo = b"\x08\0\0\0\x00\x01\x00\x01"
    echo = echo[:2] + struct.pack("!H", checksum(echo + payload)) + echo[4:] + payload
    return ethernet(ipv4(echo, 1, ORIGIN, RESPONDER))


def udp6_frame(payload: bytes = SECRET) -> bytes:
    header = struct.pack("!HHHH", 5000, 5353, 8 + len(payload), 0)
    packet = (
        struct.pack(
            "!IHBB16s16s",
            6 << 28,
            len(header) + len(payload),
            17,
            64,
            ip_address("2001:db8::11").packed,
            ip_address("2001:db8::20").packed,
        )
        + header
        + payload
    )
    return ethernet(packet, ipv6=True)


def arp_frame() -> bytes:
    body = struct.pack(
        "!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 1, b"\x02" * 6, b"\x0a\0\2\x0f", b"\0" * 6, b"\x0a\0\2\2"
    )
    return b"\xff" * 6 + b"\x02" * 6 + b"\x08\x06" + body + b"\0" * 18


def packets(blob: bytes) -> list[tuple[int, int, bytes]]:
    out, offset = [], 24
    while offset < len(blob):
        _, _, incl, orig = struct.unpack_from("<IIII", blob, offset)
        out.append((incl, orig, blob[offset + 16 : offset + 16 + incl]))
        offset += 16 + incl
    return out


def refusal(raw: bytes, **kwargs: int) -> str:
    with pytest.raises(sanitize.Refusal) as caught:
        sanitize.sanitize_bytes(raw, **kwargs)
    return caught.value.code


def test_payload_is_stripped_and_orig_len_kept() -> None:
    frames = [tcp_frame(SECRET), udp_frame(), icmp_frame(), udp6_frame()]
    raw = capture(*(record(f, at=1_700_000_000 + i) for i, f in enumerate(frames)))
    result = sanitize.sanitize_bytes(raw)
    assert SECRET not in result.capture
    assert result.manifest["payload_bytes"] == 0
    assert result.manifest["packet_count"] == 4
    assert result.manifest["source"] == "qnx-lab-tap"
    assert result.manifest["protocols"] == {"icmp": 1, "tcp": 1, "udp": 2}
    assert result.manifest["first_packet_time"] == "2023-11-14T22:13:20.000005Z"
    assert result.manifest["last_packet_time"] == "2023-11-14T22:13:23.000005Z"
    kept = packets(result.capture)
    assert [k[0] for k in kept] == [14 + 20 + 20, 14 + 20 + 8, 14 + 20 + 8, 14 + 40 + 8]
    assert [k[1] for k in kept] == [len(f) for f in frames]


def test_tcp_options_are_kept() -> None:
    options = b"\x02\x04\x05\xb4\x01\x03\x03\x07"
    result = sanitize.sanitize_bytes(capture(record(tcp_frame(SECRET, options))))
    ((incl, _, frame),) = packets(result.capture)
    assert incl == 14 + 20 + 20 + len(options)
    assert frame.endswith(options)


def test_vlan_kept_and_arp_dropped_and_counted() -> None:
    vlan = ethernet(ipv4(udp(1, 2, ORIGIN, RESPONDER) + SECRET, 17, ORIGIN, RESPONDER), vlan=True)
    result = sanitize.sanitize_bytes(capture(record(vlan), record(arp_frame())))
    assert result.manifest["packet_count"] == 1
    assert result.manifest["arp_frames_dropped"] == 1
    assert packets(result.capture)[0][0] == 18 + 20 + 8


def test_digest_matches_output() -> None:
    result = sanitize.sanitize_bytes(capture(record(udp_frame())))
    assert result.manifest["sha256"] == hashlib.sha256(result.capture).hexdigest()


def test_measured_clock_offset_preserves_fraction_and_records_provenance(tmp_path: Path) -> None:
    raw = tmp_path / "window.pcap"
    raw.write_bytes(capture(record(udp_frame()), record(udp_frame(), at=1_700_000_002)))
    opened, closed = "2023-11-14T21:43:19Z", "2023-11-14T21:43:23Z"
    measured = sanitize.measure_clock_offset(raw, opened, closed, 4096)
    assert measured["clock_offset_seconds"] == -1800
    assert opened in measured["clock_offset_measurement"]
    assert raw.exists()

    pcap, manifest_path = sanitize.sanitize_file(raw, tmp_path / "out", **measured)
    manifest = json.loads(manifest_path.read_text())
    assert manifest["clock_offset_measurement"] == measured["clock_offset_measurement"]
    assert manifest["clock_offset_seconds"] == -1800
    assert manifest["raw_first_packet_time"] == "2023-11-14T22:13:20.000005Z"
    assert manifest["raw_last_packet_time"] == "2023-11-14T22:13:22.000005Z"
    assert manifest["first_packet_time"] == "2023-11-14T21:43:20.000005Z"
    assert manifest["last_packet_time"] == "2023-11-14T21:43:22.000005Z"
    assert struct.unpack_from("<II", pcap.read_bytes(), 24) == (1_699_998_200, 5)
    assert sanitize.count_payload(pcap.read_bytes()) == 0
    assert not raw.exists()


def test_clock_offset_needs_measurement_and_valid_timestamp(tmp_path: Path) -> None:
    raw = tmp_path / "window.pcap"
    raw.write_bytes(capture(record(udp_frame(), at=1)))
    out = tmp_path / "out"
    with pytest.raises(sanitize.Refusal, match="clock_offset_measurement_required"):
        sanitize.sanitize_file(raw, out, clock_offset_seconds=-2)
    with pytest.raises(sanitize.Refusal, match="clock_offset_out_of_range"):
        sanitize.sanitize_file(
            raw, out, clock_offset_seconds=-2, clock_offset_measurement="local lab probe"
        )
    assert raw.exists() and not out.exists()


def test_header_and_framing_refusals() -> None:
    good = record(udp_frame())
    assert refusal(b"") == "bad_pcap_header"
    assert refusal(capture()) == "no_packets"
    assert refusal(capture(good, magic=0x12345678)) == "bad_pcap_header"
    assert refusal(b"\x0a\x0d\x0d\x0a" + b"\0" * 40) == "pcapng_unsupported"
    assert refusal(capture(good, linktype=101)) == "unsupported_link_or_version"
    assert refusal(capture(good[:-3])) == "truncated_record"
    assert refusal(capture(good) + b"\0\0\0") == "truncated_record_header"
    assert refusal(capture(record(udp_frame(), orig=10))) == "bad_record_length"


def test_non_ethernet_and_unknown_frames_refused() -> None:
    assert refusal(capture(record(b"\0" * 6))) == "frame_too_short"
    assert refusal(capture(record(b"\x01" * 12 + b"\x00\x2e" + b"\0" * 20))) == "not_ethernet_ii"
    assert refusal(capture(record(LLDP))) == "unsupported_ethertype"
    unknown = ethernet(ipv4(b"\0" * 20, 47, ORIGIN, RESPONDER))
    assert refusal(capture(record(unknown))) == "unsupported_protocol"
    assert refusal(capture(record(udp_frame()[: 14 + 20 + 6]))) == "l4_header_truncated"
    assert refusal(capture(record(tcp_frame()[:40]))) == "l4_header_truncated"


def test_bad_headers_are_refused() -> None:
    bad_ihl = bytearray(udp_frame())
    bad_ihl[14] = 0x44
    bad_offset = bytearray(tcp_frame())
    bad_offset[14 + 20 + 12] = 0x40
    fragment = bytearray(udp_frame())
    fragment[14 + 6 : 14 + 8] = b"\x00\x10"
    bad_udp = bytearray(udp_frame())
    bad_udp[14 + 20 + 4 : 14 + 20 + 6] = b"\x00\x04"
    cases = [
        (bad_ihl, "bad_ip_header_length"),
        (bad_offset, "bad_tcp_data_offset"),
        (fragment, "ip_fragment_unsupported"),
        (bad_udp, "bad_udp_length"),
    ]
    for frame, code in cases:
        assert refusal(capture(record(udp_frame()), record(bytes(frame)))) == code


def test_one_bad_frame_refuses_the_whole_file() -> None:
    assert refusal(capture(record(udp_frame()), record(LLDP))) == "unsupported_ethertype"


def test_size_cap() -> None:
    raw = capture(record(udp_frame()))
    assert refusal(raw, max_bytes=len(raw) - 1) == "input_too_large"
    assert sanitize.sanitize_bytes(raw, max_bytes=len(raw)).manifest["packet_count"] == 1


def test_file_flow_deletes_raw_and_refusal_writes_nothing(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    raw = raw_dir / "a.pcap"
    raw.write_bytes(capture(record(udp_frame())))
    pcap_path, manifest_path = sanitize.sanitize_file(raw, tmp_path / "sanitized")
    assert not raw.exists()
    manifest = json.loads(manifest_path.read_text())
    assert manifest["payload_bytes"] == 0 and manifest["source"] == "qnx-lab-tap"
    assert SECRET not in pcap_path.read_bytes()

    bad = raw_dir / "b.pcap"
    bad.write_bytes(capture(record(udp_frame()), record(LLDP)))
    refused_out = tmp_path / "refused"
    with pytest.raises(sanitize.Refusal):
        sanitize.sanitize_file(bad, refused_out)
    assert bad.exists() and not refused_out.exists()


def test_keep_raw_and_non_regular_input(tmp_path: Path) -> None:
    raw = tmp_path / "k.pcap"
    raw.write_bytes(capture(record(udp_frame())))
    sanitize.sanitize_file(raw, tmp_path / "o", keep_raw=True)
    assert raw.exists()
    with pytest.raises(sanitize.Refusal) as caught:
        sanitize.sanitize_file(tmp_path, tmp_path / "o2")
    assert caught.value.code == "input_not_regular_file"


def test_ipv6_hop_by_hop_is_walked_and_other_extensions_refused() -> None:
    header = struct.pack("!HHHH", 5000, 5353, 8 + len(SECRET), 0)
    hop = b"\x11\x00\x01\x04\x00\x00\x00\x00"  # next header UDP, 8 bytes, PadN

    def v6(next_header: int, extension: bytes) -> bytes:
        body = extension + header + SECRET
        fixed = struct.pack(
            "!IHBB16s16s",
            6 << 28,
            len(body),
            next_header,
            1,
            ip_address("fe80::1").packed,
            ip_address("ff02::16").packed,
        )
        return ethernet(fixed + body, ipv6=True)

    result = sanitize.sanitize_bytes(capture(record(v6(0, hop))))
    assert packets(result.capture)[0][0] == 14 + 40 + 8 + 8
    assert SECRET not in result.capture
    assert refusal(capture(record(v6(44, hop)))) == "unsupported_protocol"
    assert refusal(capture(record(v6(43, hop)))) == "unsupported_protocol"
