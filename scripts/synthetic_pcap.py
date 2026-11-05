"""Construct fixed fictional Ethernet test inputs; never parse/capture network packets."""

import struct
from dataclasses import dataclass
from ipaddress import ip_address

BASE_US = 1_793_860_200_123_456


@dataclass(frozen=True)
class Packet:
    at_us: int
    data: bytes


def checksum(data: bytes) -> int:
    padded = data + (b"\0" if len(data) % 2 else b"")
    total = int(sum(struct.unpack("!" + "H" * (len(padded) // 2), padded)))
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return total ^ 65535


def ethernet(ip: bytes, *, ipv6: bool = False, vlan: bool = False) -> bytes:
    addresses = bytes.fromhex("020000000002020000000001")
    kind = 0x86DD if ipv6 else 0x0800
    return (
        addresses
        + (struct.pack("!HHH", 0x8100, 100, kind) if vlan else struct.pack("!H", kind))
        + ip
    )


def ipv4(segment: bytes, protocol: int, origin: str, responder: str) -> bytes:
    header = struct.pack(
        "!BBHHHBBH4s4s",
        0x45,
        0,
        20 + len(segment),
        1,
        0x4000,
        64,
        protocol,
        0,
        ip_address(origin).packed,
        ip_address(responder).packed,
    )
    return header[:10] + struct.pack("!H", checksum(header)) + header[12:] + segment


def tcp(
    origin_port: int,
    responder_port: int,
    sequence: int,
    ack: int,
    flags: int,
    origin: str,
    responder: str,
) -> bytes:
    header = struct.pack(
        "!HHIIBBHHH", origin_port, responder_port, sequence, ack, 0x50, flags, 4096, 0, 0
    )
    pseudo = (
        ip_address(origin).packed
        + ip_address(responder).packed
        + struct.pack("!BBH", 0, 6, len(header))
    )
    digest = checksum(pseudo + header)
    return header[:16] + struct.pack("!H", digest) + header[18:]


def tcp_flow(port: int = 443, *, start: int = 0) -> list[Packet]:
    origin, responder = "192.0.2.11", "198.51.100.20"
    specs = [
        (False, 100, 0, 2),
        (True, 200, 101, 18),
        (False, 101, 201, 16),
        (False, 101, 201, 17),
        (True, 201, 102, 17),
        (False, 102, 202, 16),
    ]
    result = []
    for index, (reverse, seq, ack, flags) in enumerate(specs):
        src, dst = (responder, origin) if reverse else (origin, responder)
        sport, dport = (port, 49152) if reverse else (49152, port)
        segment = tcp(sport, dport, seq, ack, flags, src, dst)
        result.append(
            Packet(BASE_US + start + index * 100_000, ethernet(ipv4(segment, 6, src, dst)))
        )
    return result


def header_capture() -> bytes:
    return pcap(tcp_flow())


def udp(origin_port: int, responder_port: int, origin: str, responder: str) -> bytes:
    src, dst = ip_address(origin), ip_address(responder)
    header = struct.pack("!HHHH", origin_port, responder_port, 8, 0)
    if src.version == 6:
        pseudo = src.packed + dst.packed + struct.pack("!I3xB", len(header), 17)
    else:
        pseudo = src.packed + dst.packed + struct.pack("!BBH", 0, 17, len(header))
    digest = checksum(pseudo + header) or 65535
    return header[:6] + struct.pack("!H", digest)


def header_matrix_capture() -> bytes:
    # Port values are transport metadata, never application service identification.
    packets = tcp_flow(80) + tcp_flow(443, start=1_000_000)
    origin, responder = "192.0.2.11", "198.51.100.20"
    for index, (port, vlan) in enumerate([(53, False), (4789, False), (123, True)]):
        segment = udp(53001 + index, port, origin, responder)
        packets.append(
            Packet(
                BASE_US + 2_000_000 + index * 100_000,
                ethernet(ipv4(segment, 17, origin, responder), vlan=vlan),
            )
        )
    origin6, responder6 = "2001:db8::11", "2001:db8::20"
    segment6 = udp(53004, 5353, origin6, responder6)
    ip6 = (
        struct.pack(
            "!IHBB16s16s",
            6 << 28,
            len(segment6),
            17,
            64,
            ip_address(origin6).packed,
            ip_address(responder6).packed,
        )
        + segment6
    )
    packets.append(Packet(BASE_US + 2_400_000, ethernet(ip6, ipv6=True)))
    icmp = b"\x08\0\0\0\x00\x01\x00\x01"
    icmp = icmp[:2] + struct.pack("!H", checksum(icmp)) + icmp[4:]
    packets.append(Packet(BASE_US + 2_500_000, ethernet(ipv4(icmp, 1, origin, responder))))
    return pcap(packets)


def pcap(packets: list[Packet]) -> bytes:
    result = bytearray(struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
    for packet in sorted(packets, key=lambda item: item.at_us):
        seconds, microseconds = divmod(packet.at_us, 1_000_000)
        result.extend(
            struct.pack("<IIII", seconds, microseconds, len(packet.data), len(packet.data))
        )
        result.extend(packet.data)
    return bytes(result)
