"""Fixed fictional failed-connection captures and the zero-payload assertion.

Constructs fixed Ethernet test inputs only; it never parses or captures network traffic from a
device. The first-party generator file ``scripts/synthetic_pcap.py`` stays byte-identical so the
reviewed Zeek manifest digest is unchanged.
"""

import struct

from scripts.synthetic_pcap import (
    BASE_US,
    Packet,
    ethernet,
    header_capture,
    header_matrix_capture,
    ipv4,
    pcap,
    tcp,
)

SYN, RST_ACK = 2, 20
ORIGIN, RESPONDER = "192.0.2.11", "198.51.100.20"
FIXED_HEADERS = {17: 8, 1: 8}  # UDP and ICMP echo; TCP length comes from its data offset


def failure_capture(count: int) -> bytes:
    """Alternating S0 (unanswered SYN) and REJ (SYN answered by RST) flows, 5 s apart."""
    if not 1 <= count <= 12:
        raise ValueError("failure_count_out_of_range")
    packets: list[Packet] = []
    for index in range(count):
        at = BASE_US + index * 5_000_000
        port = 49152 + index
        syn = tcp(port, 443, 100 + index, 0, SYN, ORIGIN, RESPONDER)
        packets.append(Packet(at, ethernet(ipv4(syn, 6, ORIGIN, RESPONDER))))
        if index % 2:  # REJ: the responder resets without completing the handshake
            rst = tcp(443, port, 0, 101 + index, RST_ACK, RESPONDER, ORIGIN)
            packets.append(Packet(at + 1_000, ethernet(ipv4(rst, 6, RESPONDER, ORIGIN))))
    return pcap(packets)


def assert_zero_payload(capture: bytes) -> int:
    """Raise unless every packet is exactly Ethernet/IP/transport headers; return packet count."""
    if len(capture) < 24 or struct.unpack("<IHHIIII", capture[:24])[0] != 0xA1B2C3D4:
        raise ValueError("unsupported_capture_header")
    offset, packets = 24, 0
    while offset < len(capture):
        _, _, captured, original = struct.unpack("<IIII", capture[offset : offset + 16])
        data = capture[offset + 16 : offset + 16 + captured]
        offset += 16 + captured
        if captured != original or len(data) != captured:
            raise ValueError("truncated_packet")
        kind = struct.unpack("!H", data[12:14])[0]
        start = 14
        if kind == 0x8100:
            kind, start = struct.unpack("!H", data[16:18])[0], 18
        if kind == 0x0800:
            protocol, header = data[start + 9], (data[start] & 0x0F) * 4
        elif kind == 0x86DD:
            protocol, header = data[start + 6], 40
        else:
            raise ValueError("unsupported_ethertype")
        transport = start + header
        if protocol == 6:
            expected = transport + (data[transport + 12] >> 4) * 4
        elif protocol in FIXED_HEADERS:
            expected = transport + FIXED_HEADERS[protocol]
        else:
            raise ValueError("unsupported_protocol")
        if captured != expected:
            raise ValueError("payload_bytes_present")
        packets += 1
    return packets


def datasets() -> dict[str, tuple[bytes, int]]:
    """Dataset name to (capture bytes, expected Zeek connection count)."""
    return {
        "header": (header_capture(), 1),
        "matrix": (header_matrix_capture(), 7),
        "failures": (failure_capture(6), 6),
        "failure-near-miss": (failure_capture(4), 4),
    }
