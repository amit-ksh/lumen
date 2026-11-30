"""Run the pinned header-only Zeek profile on one sanitized lab-tap PCAP (ADR-0065 point 4).

Lab only. The input must be a ``*.sanitized.pcap`` written by ``scripts/qnx_tap_sanitize.py``
with its manifest beside it. The manifest must say ``source: qnx-lab-tap`` and
``payload_bytes: 0``, its digest must equal the file, and the capture is re-checked to be
header-only before Zeek sees it. Zeek runs in the same strict container as ``mg pcap-source``
(no network, read-only, capabilities dropped). Only ``conn.log`` is accepted; every line is
validated against the reviewed connection contract. The result is a ``connections.jsonl`` under
``data/generated/qnx-tap/<sha256-prefix>/`` that the forwarder can read. Nothing is sent to the
API here.
"""

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from uuid import uuid4

from lumen_contracts.network import MetadataDecodeError, parse_connection

from scripts import qnx_tap_sanitize, zeek_verify

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = ROOT / "data" / "generated" / "qnx-tap"
ALLOWED_OUTPUT = frozenset({"conn.log", "inventory.txt", "diagnostics.txt"})
MAX_CONN_LOG_BYTES = 8 * 1024 * 1024


class Refusal(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def load_manifest(pcap: Path) -> dict[str, object]:
    """Return the manifest only if it vouches for this exact header-only lab capture."""
    suffix = ".sanitized.pcap"
    if not pcap.name.endswith(suffix) or not pcap.is_file() or pcap.is_symlink():
        raise Refusal("sanitized_pcap_required")
    manifest_path = pcap.with_name(pcap.name[: -len(suffix)] + ".sanitized.manifest.json")
    if not manifest_path.is_file() or manifest_path.stat().st_size > 65_536:
        raise Refusal("manifest_required")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except ValueError:
        raise Refusal("manifest_invalid") from None
    capture = pcap.read_bytes()
    if (
        not isinstance(manifest, dict)
        or manifest.get("source") != qnx_tap_sanitize.SOURCE
        or manifest.get("lab_only") is not True
        or manifest.get("payload_bytes") != 0
        or manifest.get("sha256") != zeek_verify.digest(capture)
    ):
        raise Refusal("manifest_does_not_match_lab_tap_capture")
    offset = manifest.get("clock_offset_seconds")
    measurement = manifest.get("clock_offset_measurement")
    if ("clock_offset_seconds" in manifest or "clock_offset_measurement" in manifest) and (
        type(offset) is not int
        or not isinstance(measurement, str)
        or not measurement.strip()
        or not measurement.isprintable()
        or len(measurement) > 500
    ):
        raise Refusal("invalid_clock_offset_evidence")
    try:
        if len(capture) < 24 or qnx_tap_sanitize.count_payload(capture) != 0:
            raise Refusal("payload_bytes_present")
    except (qnx_tap_sanitize.Refusal, KeyError):
        raise Refusal("capture_not_header_only") from None
    return manifest


def run_zeek(pcap: Path) -> bytes:
    config = zeek_verify.runtime()
    inspected = zeek_verify.docker(
        [
            "image",
            "inspect",
            "--format",
            "{{json .RepoDigests}}|{{.Os}}|{{.Architecture}}|{{.Id}}",
            config["image"],
        ]
    )
    if (
        inspected.returncode
        or "|linux|amd64|" not in inspected.stdout
        or config["image"].split("@", 1)[1] not in inspected.stdout
    ):
        raise Refusal("pinned_image_required")
    work = ROOT / "artifacts" / ("qnx-tap-import-" + uuid4().hex)
    if "," in str(work):
        raise Refusal("unsupported_mount_path")
    work.mkdir(parents=True)
    staged = work / "input.pcap"
    try:
        shutil.copyfile(pcap, staged)
        before = set(work.iterdir())
        result = zeek_verify.container(config, work, input_file=staged)
        if result.returncode or result.stderr.strip():
            raise Refusal("strict_replay_failed")
        zeek_verify.inventory(result.stdout, config["allowed_analyzers"])
        output = (set(work.iterdir()) - before).pop()
        names = {item.name for item in output.iterdir()}
        if "conn.log" not in names or names - ALLOWED_OUTPUT:
            raise Refusal("unexpected_output_file")
        conn = output / "conn.log"
        if conn.stat().st_size > MAX_CONN_LOG_BYTES:
            raise Refusal("conn_log_too_large")
        return conn.read_bytes()
    except zeek_verify.CleanupUnverified:
        raise Refusal("cleanup_unverified") from None
    except ValueError:
        raise Refusal("strict_replay_failed") from None
    finally:
        shutil.rmtree(work, ignore_errors=True)


def validate(conn_log: bytes) -> dict[str, object]:
    """Accept only reviewed fields, no service label; count what Zeek saw."""
    protocols: dict[str, int] = {}
    ports: dict[str, int] = {}
    lines = conn_log.splitlines()
    for line in lines:
        if set(json.loads(line)) - zeek_verify.ALLOWED_FIELDS:
            raise Refusal("unexpected_connection_field")
        try:
            record = parse_connection(line)
        except MetadataDecodeError:
            raise Refusal("invalid_connection_record") from None
        if record.service is not None:
            raise Refusal("unexpected_application_observation")
        protocols[str(record.proto)] = protocols.get(str(record.proto), 0) + 1
        key = f"{record.proto}/{record.responder_port}"
        ports[key] = ports.get(key, 0) + 1
    return {
        "connection_count": len(lines),
        "protocols": dict(sorted(protocols.items())),
        "responder_ports": dict(sorted(ports.items())),
    }


def import_capture(pcap: Path) -> Path:
    manifest = load_manifest(pcap)
    conn_log = run_zeek(pcap)
    summary = validate(conn_log)
    digest = str(manifest["sha256"])
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise Refusal("manifest_invalid")
    target = OUTPUT_ROOT / digest[:16]
    target.mkdir(parents=True, exist_ok=True)
    (target / "connections.jsonl").write_bytes(conn_log)
    (target / "import.json").write_text(
        json.dumps(
            {
                "source": qnx_tap_sanitize.SOURCE,
                "lab_only": True,
                "profile": "strict-metadata-v1",
                "zeek_image": zeek_verify.runtime()["image"],
                "pcap_sha256": digest,
                "packet_count": manifest.get("packet_count"),
                "payload_bytes": 0,
                **{
                    key: manifest[key]
                    for key in (
                        "clock_offset_seconds",
                        "clock_offset_measurement",
                        "raw_first_packet_time",
                        "raw_last_packet_time",
                    )
                    if key in manifest
                },
                **summary,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pcap", type=Path, help="a *.sanitized.pcap with its manifest beside it")
    args = parser.parse_args(argv)
    try:
        target = import_capture(args.pcap)
    except Refusal as refusal:
        print(f"error: {refusal.code}; nothing was written or forwarded", file=sys.stderr)
        return 1
    print((target / "import.json").read_text(), end="")
    print(f"connections: {target / 'connections.jsonl'}\nnothing was sent to the API")
    return 0


if __name__ == "__main__":
    sys.exit(main())
