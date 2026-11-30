"""Forwarder ``--qnx-tap`` input (ADR-0065 point 4): one sanitized lab-tap import, by id only.

The id names a directory the importer wrote under ``data/generated/qnx-tap/``. Nothing here reads
an arbitrary path, an interface or a PCAP. Before any request is built, ``import.json`` must say
``source: qnx-lab-tap``, ``lab_only``, ``payload_bytes: 0`` and carry a PCAP digest that matches
the directory name, and every ``connections.jsonl`` line must be a reviewed connection record.
The byte counters Zeek derives from IP/UDP/TCP length headers are accepted here (they are header
sizes, not captured content); the reviewed-fixture zero-byte rule is unchanged elsewhere.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import UUID

from lumen_contracts.machine import QnxLabTapSourceRegister
from lumen_contracts.network import (
    MetadataDecodeError,
    ZeekConnection,
    parse_connection,
    record_digest,
)
from lumen_runtime.private_files import PrivateFileError, _no_link

from lumen_forwarder.errors import ForwarderError

TAP_ID = re.compile(r"^[a-f0-9]{16}$")
SOURCE = "qnx-lab-tap"
MAX_RECORDS = 10_000
MAX_CONNECTIONS_BYTES = 2_097_152
MAX_MANIFEST_BYTES = 65_536
ZEEK_IMAGE = re.compile(r"^zeek/zeek:[0-9.]{1,16}@sha256:([a-f0-9]{64})$")


@dataclass(frozen=True)
class TapInput:
    tap_id: str
    path: Path
    content: bytes
    fixture_id: str
    manifest_sha256: str
    content_sha256: str
    pcap_sha256: str
    zeek_runtime_digest: str
    record_count: int
    synthetic_start_at: datetime
    synthetic_end_at: datetime
    registration: QnxLabTapSourceRegister
    expected: tuple[tuple[str, ZeekConnection], ...]


def tap_key(pcap_sha256: str, ordinal: int) -> str:
    """Must match the server's ``tap_record_key``; stable across replays of the same import."""
    return f"qnx-{pcap_sha256[:12]}-{ordinal:05d}"


def _read(path: Path, limit: int) -> bytes:
    try:
        info = _no_link(path)
    except PrivateFileError:
        raise ForwarderError("qnx_tap_unavailable") from None
    if not path.is_file() or info.st_nlink != 1 or info.st_size > limit:
        raise ForwarderError("qnx_tap_unavailable")
    with path.open("rb") as handle:
        content = handle.read(limit + 1)
    if len(content) > limit or not content:
        raise ForwarderError("qnx_tap_unavailable")
    return content


def load_tap(root: Path, tap_id: str, *, simulation_run_id: UUID | None = None) -> TapInput:
    if not isinstance(tap_id, str) or not TAP_ID.fullmatch(tap_id):
        raise ForwarderError("invalid_qnx_tap_id")
    base = root / "data" / "generated" / "qnx-tap"
    directory = base / tap_id
    try:
        for ancestor in (root / "data", root / "data" / "generated", base, directory):
            _no_link(ancestor)  # refuses a symlink or reparse point at every level
            if not ancestor.is_dir():
                raise ForwarderError("qnx_tap_unavailable")
        manifest_bytes = _read(directory / "import.json", MAX_MANIFEST_BYTES)
        content = _read(directory / "connections.jsonl", MAX_CONNECTIONS_BYTES)
        manifest = json.loads(manifest_bytes)
    except (OSError, ValueError, PrivateFileError):
        raise ForwarderError("qnx_tap_unavailable") from None
    pcap = manifest.get("pcap_sha256") if isinstance(manifest, dict) else None
    image = manifest.get("zeek_image") if isinstance(manifest, dict) else None
    packets = manifest.get("packet_count") if isinstance(manifest, dict) else None
    match = ZEEK_IMAGE.fullmatch(image) if isinstance(image, str) else None
    if (
        not isinstance(manifest, dict)
        or manifest.get("source") != SOURCE
        or manifest.get("lab_only") is not True
        or type(manifest.get("payload_bytes")) is not int
        or manifest.get("payload_bytes") != 0
        or not isinstance(pcap, str)
        or not re.fullmatch(r"[a-f0-9]{64}", pcap)
        or not pcap.startswith(tap_id)
        or type(packets) is not int
        or packets < 1
        or match is None
    ):
        raise ForwarderError("qnx_tap_manifest_mismatch")
    rows: list[tuple[str, ZeekConnection]] = []
    try:
        for line in content.splitlines(keepends=True):
            if not line.endswith(b"\n"):
                raise ForwarderError("qnx_tap_manifest_mismatch")
            rows.append((tap_key(pcap, len(rows)), parse_connection(line)))
    except MetadataDecodeError:
        raise ForwarderError("qnx_tap_manifest_mismatch") from None
    if (
        not rows
        or len(rows) > MAX_RECORDS
        or manifest.get("connection_count") != len(rows)
        or any(record.service is not None for _, record in rows)
    ):
        raise ForwarderError("qnx_tap_manifest_mismatch")
    # The server derives completion bounds from event times: start/end are the exact min/max.
    times = [record.observed_at for _, record in rows]
    start, end = min(times), max(times)
    content_sha = hashlib.sha256(content).hexdigest()
    registration = QnxLabTapSourceRegister(
        input_kind="qnx_lab_tap",
        pcap_sha256=pcap,
        packet_count=packets,
        payload_bytes=0,
        import_manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
        connections_sha256=content_sha,
        zeek_runtime_digest=match.group(1),
        record_count=len(rows),
        window_start_at=start,
        window_end_at=end,
        simulation_run_id=simulation_run_id,
    )
    return TapInput(
        tap_id=tap_id,
        path=directory / "connections.jsonl",
        content=content,
        fixture_id="qnx-tap-" + pcap[:16],
        manifest_sha256=registration.import_manifest_sha256,
        content_sha256=content_sha,
        pcap_sha256=pcap,
        zeek_runtime_digest=registration.zeek_runtime_digest,
        record_count=len(rows),
        synthetic_start_at=start,
        synthetic_end_at=end,
        registration=registration,
        expected=tuple(rows),
    )


def digests(tap: TapInput) -> list[list[str]]:
    return [[key, record_digest(record)] for key, record in sorted(tap.expected)]
