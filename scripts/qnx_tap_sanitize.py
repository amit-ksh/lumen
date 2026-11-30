"""Rewrite one QEMU lab-tap dump into a payload-free PCAP plus a JSON manifest (ADR-0065 point 4).

Lab only. The input is a classic libpcap file written by QEMU ``filter-dump`` on the guest netdev
of the synthetic QNX lab VM. There is no interface capture, socket or device code here: only a
regular file path is read. Every accepted frame is cut exactly at the end of its transport header
(TCP data offset, UDP 8 bytes, ICMP/ICMPv6 8 bytes) with ``incl_len`` reduced and ``orig_len``
kept, so volume is still visible to Zeek while no application byte survives. Anything that cannot
be parsed completely is refused and nothing is written; the raw file is deleted only after the
sanitized output and manifest are in place.
"""

import argparse
import hashlib
import json
import os
import stat
import struct
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SOURCE = "qnx-lab-tap"
MANIFEST_VERSION = 1
MAX_INPUT_BYTES = 64 * 1024 * 1024
MAX_PACKETS = 500_000
MAX_RECORD_BYTES = 262_144
LINKTYPE_ETHERNET = 1

ETH_IPV4, ETH_ARP, ETH_VLAN, ETH_IPV6 = 0x0800, 0x0806, 0x8100, 0x86DD
PROTO_ICMP, PROTO_TCP, PROTO_UDP, PROTO_ICMPV6 = 1, 6, 17, 58
IPV6_SKIPPABLE = {0, 60}
FIXED_L4 = {PROTO_UDP: 8, PROTO_ICMP: 8, PROTO_ICMPV6: 8}

# magic -> (struct byte-order prefix, nanosecond timestamps)
MAGICS = {
    b"\xd4\xc3\xb2\xa1": ("<", False),
    b"\xa1\xb2\xc3\xd4": (">", False),
    b"\x4d\x3c\xb2\xa1": ("<", True),
    b"\xa1\xb2\x3c\x4d": (">", True),
}
PCAPNG_MAGIC = b"\x0a\x0d\x0d\x0a"


class Refusal(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class Result:
    capture: bytes
    manifest: dict[str, Any]


@dataclass
class _Stats:
    packets: int = 0
    payload_bytes: int = 0
    first_us: int | None = None
    last_us: int | None = None
    arp_dropped: int = 0
    protocols: dict[str, int] = field(default_factory=dict)


def _header_end(frame: bytes) -> tuple[int, str] | None:
    """Offset just past the transport header, with a protocol label, or None for ARP.

    Raises Refusal for anything that is not a complete Ethernet II frame of a supported kind.
    """
    if len(frame) < 14:
        raise Refusal("frame_too_short")
    kind = struct.unpack_from("!H", frame, 12)[0]
    start = 14
    if kind == ETH_VLAN:
        if len(frame) < 18:
            raise Refusal("frame_too_short")
        kind = struct.unpack_from("!H", frame, 16)[0]
        start = 18
    if kind < 0x0600:
        raise Refusal("not_ethernet_ii")
    if kind == ETH_ARP:
        if len(frame) < start + 28:
            raise Refusal("arp_truncated")
        hw, proto, hlen, plen = struct.unpack_from("!HHBB", frame, start)
        if (hw, proto, hlen, plen) != (1, ETH_IPV4, 6, 4):
            raise Refusal("arp_unsupported")
        return None
    if kind == ETH_IPV4:
        if len(frame) < start + 20:
            raise Refusal("ip_header_truncated")
        if frame[start] >> 4 != 4:
            raise Refusal("bad_ip_version")
        ihl = (frame[start] & 0x0F) * 4
        if ihl < 20 or len(frame) < start + ihl:
            raise Refusal("bad_ip_header_length")
        total = struct.unpack_from("!H", frame, start + 2)[0]
        if struct.unpack_from("!H", frame, start + 6)[0] & 0x3FFF:
            raise Refusal("ip_fragment_unsupported")
        protocol = frame[start + 9]
        transport = start + ihl
        ip_payload = total - ihl
    elif kind == ETH_IPV6:
        if len(frame) < start + 40:
            raise Refusal("ip_header_truncated")
        if frame[start] >> 4 != 6:
            raise Refusal("bad_ip_version")
        protocol = frame[start + 6]
        transport = start + 40
        ip_payload = struct.unpack_from("!H", frame, start + 4)[0]
        # Only hop-by-hop and destination options may precede the transport header.
        hops = 0
        while protocol in IPV6_SKIPPABLE:
            hops += 1
            if hops > 4 or len(frame) < transport + 8:
                raise Refusal("ipv6_extension_unsupported")
            protocol, extension = frame[transport], (frame[transport + 1] + 1) * 8
            transport += extension
            ip_payload -= extension
    else:
        raise Refusal("unsupported_ethertype")
    if protocol == PROTO_TCP:
        if len(frame) < transport + 14:
            raise Refusal("l4_header_truncated")
        length = (frame[transport + 12] >> 4) * 4
        if length < 20:
            raise Refusal("bad_tcp_data_offset")
        label = "tcp"
    elif protocol in FIXED_L4:
        length = FIXED_L4[protocol]
        label = {PROTO_UDP: "udp", PROTO_ICMP: "icmp", PROTO_ICMPV6: "icmpv6"}[protocol]
    else:
        raise Refusal("unsupported_protocol")
    end = transport + length
    if len(frame) < end or ip_payload < length:
        raise Refusal("l4_header_truncated")
    if protocol == PROTO_UDP and struct.unpack_from("!H", frame, transport + 4)[0] < 8:
        raise Refusal("bad_udp_length")
    return end, label


def _iso(microseconds: int) -> str:
    seconds, micro = divmod(microseconds, 1_000_000)
    stamp = datetime.fromtimestamp(seconds, UTC)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S") + f".{micro:06d}Z"


def sanitize_bytes(
    raw: bytes, *, max_bytes: int = MAX_INPUT_BYTES, clock_offset_seconds: int = 0
) -> Result:
    """Return the payload-free capture and manifest, or raise Refusal and produce nothing."""
    if len(raw) > max_bytes:
        raise Refusal("input_too_large")
    if len(raw) < 24:
        raise Refusal("bad_pcap_header")
    if raw[:4] == PCAPNG_MAGIC:
        raise Refusal("pcapng_unsupported")
    if raw[:4] not in MAGICS:
        raise Refusal("bad_pcap_header")
    order, nano = MAGICS[raw[:4]]
    _, major, minor, _, _, snaplen, linktype = struct.unpack(order + "IHHiIII", raw[:24])
    if (major, minor) != (2, 4) or linktype != LINKTYPE_ETHERNET:
        raise Refusal("unsupported_link_or_version")
    out = bytearray(raw[:24])
    stats = _Stats()
    offset = 24
    while offset < len(raw):
        if len(raw) - offset < 16:
            raise Refusal("truncated_record_header")
        seconds, fraction, incl, orig = struct.unpack_from(order + "IIII", raw, offset)
        offset += 16
        if incl > MAX_RECORD_BYTES or incl > snaplen or orig < incl:
            raise Refusal("bad_record_length")
        if offset + incl > len(raw):
            raise Refusal("truncated_record")
        frame = raw[offset : offset + incl]
        offset += incl
        if stats.packets + stats.arp_dropped >= MAX_PACKETS:
            raise Refusal("too_many_packets")
        micro = fraction // 1000 if nano else fraction
        if micro >= 1_000_000:
            raise Refusal("bad_timestamp")
        located = _header_end(frame)
        if located is None:
            stats.arp_dropped += 1
            continue
        end, label = located
        stamp = seconds * 1_000_000 + micro
        stats.first_us = stamp if stats.first_us is None else min(stats.first_us, stamp)
        stats.last_us = stamp if stats.last_us is None else max(stats.last_us, stamp)
        corrected = seconds + clock_offset_seconds
        if not 0 <= corrected <= 0xFFFFFFFF:
            raise Refusal("clock_offset_out_of_range")
        out += struct.pack(order + "IIII", corrected, fraction, end, orig)
        out += frame[:end]
        stats.packets += 1
        stats.protocols[label] = stats.protocols.get(label, 0) + 1
    if stats.packets == 0:
        raise Refusal("no_packets")
    capture = bytes(out)
    stats.payload_bytes = count_payload(capture)
    if stats.payload_bytes != 0:
        raise Refusal("payload_bytes_present")
    assert stats.first_us is not None and stats.last_us is not None
    manifest: dict[str, Any] = {
        "manifest_version": MANIFEST_VERSION,
        "source": SOURCE,
        "lab_only": True,
        "synthetic": True,
        "sha256": hashlib.sha256(capture).hexdigest(),
        "packet_count": stats.packets,
        "payload_bytes": stats.payload_bytes,
        "first_packet_time": _iso(stats.first_us + clock_offset_seconds * 1_000_000),
        "last_packet_time": _iso(stats.last_us + clock_offset_seconds * 1_000_000),
        "protocols": dict(sorted(stats.protocols.items())),
        "arp_frames_dropped": stats.arp_dropped,
        "output_bytes": len(capture),
        "sanitized_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if clock_offset_seconds:
        manifest.update(
            raw_first_packet_time=_iso(stats.first_us), raw_last_packet_time=_iso(stats.last_us)
        )
    return Result(capture, manifest)


def count_payload(capture: bytes) -> int:
    """Re-walk the output and count bytes beyond each transport header (must be zero)."""
    order = MAGICS[capture[:4]][0]
    offset, extra = 24, 0
    while offset < len(capture):
        _, _, incl, _ = struct.unpack_from(order + "IIII", capture, offset)
        frame = capture[offset + 16 : offset + 16 + incl]
        offset += 16 + incl
        located = _header_end(frame)
        if located is None:
            raise Refusal("arp_in_output")
        extra += len(frame) - located[0]
    return extra


def _require_regular(path: Path) -> None:
    info = os.lstat(path)
    if not stat.S_ISREG(info.st_mode):
        raise Refusal("input_not_regular_file")


def _read_raw(raw_path: Path, max_bytes: int) -> bytes:
    try:
        _require_regular(raw_path)
    except OSError:
        raise Refusal("input_unreadable") from None
    if raw_path.stat().st_size > max_bytes:
        raise Refusal("input_too_large")
    with raw_path.open("rb") as handle:
        return handle.read(max_bytes + 1)


def measure_clock_offset(
    raw_path: Path, opened: str, closed: str, max_bytes: int
) -> dict[str, Any]:
    """Estimate the signed correction from host UTC before open and after close."""
    try:
        start, end = (datetime.fromisoformat(ts) for ts in (opened, closed))
        if any(ts.tzinfo is None for ts in (start, end)):
            raise ValueError
        if not 0 < (end - start).total_seconds() <= 65:
            raise ValueError
    except ValueError:
        raise Refusal("invalid_clock_window") from None
    raw = _read_raw(raw_path, max_bytes)
    manifest = sanitize_bytes(raw, max_bytes=max_bytes).manifest
    first, last = (
        datetime.fromisoformat(manifest[key]) for key in ("first_packet_time", "last_packet_time")
    )
    lower = (start - first).total_seconds()
    upper = (end - last).total_seconds()
    if lower > upper:
        raise Refusal("packet_span_exceeds_clock_window")
    return {
        "clock_offset_seconds": round((lower + upper) / 2),
        "clock_offset_measurement": (
            f"Host UTC bracket {opened} to {closed}; raw PCAP {manifest['first_packet_time']} "
            f"to {manifest['last_packet_time']}; offset bounds {lower:.3f} to {upper:.3f} s "
            "before rounding"
        ),
    }


def sanitize_file(
    raw_path: Path,
    out_dir: Path,
    *,
    keep_raw: bool = False,
    max_bytes: int = MAX_INPUT_BYTES,
    clock_offset_seconds: int | None = None,
    clock_offset_measurement: str | None = None,
) -> tuple[Path, Path]:
    """Sanitize one dump; write ``<stem>.sanitized.pcap`` and ``.manifest.json``; delete the raw."""
    if (clock_offset_seconds is None) != (clock_offset_measurement is None) or (
        clock_offset_measurement is not None
        and (
            not clock_offset_measurement.strip()
            or not clock_offset_measurement.isprintable()
            or len(clock_offset_measurement) > 500
        )
    ):
        raise Refusal("clock_offset_measurement_required")
    raw = _read_raw(raw_path, max_bytes)
    result = sanitize_bytes(
        raw, max_bytes=max_bytes, clock_offset_seconds=clock_offset_seconds or 0
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    capture_path = out_dir / (raw_path.stem + ".sanitized.pcap")
    manifest_path = out_dir / (raw_path.stem + ".sanitized.manifest.json")
    if capture_path.resolve() == raw_path.resolve():
        raise Refusal("output_equals_input")
    manifest = dict(result.manifest, input_sha256=hashlib.sha256(raw).hexdigest())
    if clock_offset_seconds is not None:
        manifest.update(
            clock_offset_seconds=clock_offset_seconds,
            clock_offset_measurement=clock_offset_measurement,
        )
    temp_capture = capture_path.with_suffix(".pcap.tmp")
    temp_manifest = manifest_path.with_suffix(".json.tmp")
    try:
        temp_capture.write_bytes(result.capture)
        temp_manifest.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        os.replace(temp_capture, capture_path)
        os.replace(temp_manifest, manifest_path)
    finally:
        temp_capture.unlink(missing_ok=True)
        temp_manifest.unlink(missing_ok=True)
    if not keep_raw:
        raw_path.unlink()
    return capture_path, manifest_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path, help="QEMU filter-dump classic pcap (regular file)")
    parser.add_argument("--out-dir", type=Path, default=None, help="default: ../sanitized")
    parser.add_argument("--keep-raw", action="store_true", help="debugging only; default deletes")
    parser.add_argument("--max-bytes", type=int, default=MAX_INPUT_BYTES)
    correction = parser.add_mutually_exclusive_group()
    correction.add_argument("--clock-offset-seconds", type=int, help="signed seconds to add")
    correction.add_argument(
        "--measure-clock-offset",
        nargs=2,
        metavar=("HOST_OPEN_UTC", "HOST_CLOSE_UTC"),
        help="estimate the offset from a short host UTC bracket without writing a capture",
    )
    parser.add_argument("--clock-offset-measurement", help="how the signed offset was measured")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or (args.raw.resolve().parent.parent / "sanitized")
    try:
        if args.measure_clock_offset:
            opened, closed = args.measure_clock_offset
            print(json.dumps(measure_clock_offset(args.raw, opened, closed, args.max_bytes)))
            return 0
        capture, manifest = sanitize_file(
            args.raw,
            out_dir,
            keep_raw=args.keep_raw,
            max_bytes=args.max_bytes,
            clock_offset_seconds=args.clock_offset_seconds,
            clock_offset_measurement=args.clock_offset_measurement,
        )
    except Refusal as refusal:
        print(f"refused: {refusal.code}; nothing was written", file=sys.stderr)
        return 1
    print(f"sanitized: {capture}\nmanifest: {manifest}")
    print(manifest.read_text(), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
