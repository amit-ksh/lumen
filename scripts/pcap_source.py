"""Replay one reviewed synthetic PCAP through the pinned strict Zeek image, then forward it.

The only input is a catalog id. There is no path, interface, script, log-name or capture
argument: the PCAP is rebuilt from the fixed generator, its digest must equal the catalog, it
must carry zero application bytes, Zeek may emit only ``conn.log``, and the reviewed packaged
conn.log (never the fresh run's bytes, whose UIDs differ) is what the forwarder sends.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from mediguard_contracts.pcap_catalog import (
    CATALOG_ID,
    PcapEntry,
    reviewed_pcap_input,
)
from mediguard_contracts.pcap_catalog import pcap_catalog as load_catalog

from scripts import zeek_verify
from scripts.synthetic_pcap_failures import assert_zero_payload, datasets

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_OUTPUT = frozenset({"conn.log", "inventory.txt", "diagnostics.txt"})


class Refusal(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def select_entry(catalog_id: str) -> PcapEntry:
    if not re.fullmatch(CATALOG_ID, catalog_id):
        raise Refusal("invalid_catalog_id")
    entry = next((item for item in load_catalog().entries if item.catalog_id == catalog_id), None)
    if entry is None:
        raise Refusal("unknown_catalog_entry")
    if entry.zeek_output is None:
        raise Refusal("native_zeek_output_not_reviewed")
    return entry


def rebuild_capture(entry: PcapEntry) -> bytes:
    capture = datasets()[entry.dataset][0]
    if zeek_verify.digest(capture) != entry.pcap_sha256:
        raise Refusal("pcap_digest_mismatch")
    try:
        assert_zero_payload(capture)
    except ValueError:
        raise Refusal("payload_bytes_present") from None
    return capture


def check_output(output: Path, entry: PcapEntry) -> None:
    """Accept only a header-only conn.log whose facts equal the reviewed packaged log."""
    names = {item.name for item in output.iterdir()}
    if "conn.log" not in names or names - ALLOWED_OUTPUT:
        raise Refusal("unexpected_output_file")
    approved, reviewed = reviewed_pcap_input(entry.catalog_id)
    try:
        fresh = zeek_verify.records((output / "conn.log").read_bytes(), approved.record_count)
    except ValueError:
        raise Refusal("unexpected_connection_records") from None
    expected = sorted(
        (record for _, record in reviewed),
        key=lambda item: (
            item.observed_us,
            str(item.origin_ip),
            item.origin_port,
            item.responder_port,
        ),
    )
    # Fresh runs get new UIDs, so only the connection facts are compared.
    if [row.model_dump(exclude={"uid"}) for row in fresh] != [
        row.model_dump(exclude={"uid"}) for row in expected
    ]:
        raise Refusal("zeek_output_differs_from_reviewed_log")


def replay(entry: PcapEntry) -> None:
    capture = rebuild_capture(entry)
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
    root = ROOT / "artifacts" / ("pcap-source-" + uuid4().hex)
    root.mkdir(parents=True)
    path = root / "input.pcap"
    path.write_bytes(capture)
    try:
        before = set(root.iterdir())
        result = zeek_verify.container(config, root, input_file=path)
        if result.returncode or result.stderr.strip():
            raise Refusal("strict_replay_failed")
        zeek_verify.inventory(result.stdout, config["allowed_analyzers"])
        check_output((set(root.iterdir()) - before).pop(), entry)
    except zeek_verify.CleanupUnverified:
        raise Refusal("cleanup_unverified") from None
    except ValueError:
        raise Refusal("strict_replay_failed") from None
    finally:
        path.unlink(missing_ok=True)


def hand_off(catalog_id: str, api_port: int) -> int:
    command = [
        sys.executable,
        "-m",
        "mediguard_forwarder",
        "--pcap-catalog",
        catalog_id,
        "--api-port",
        str(api_port),
    ]
    return subprocess.run(command, cwd=ROOT, check=False).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog_id")
    parser.add_argument("--api-port", type=int, default=8000)
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.api_port <= 65535:
            raise Refusal("invalid_api_port")
        entry = select_entry(args.catalog_id)
        replay(entry)
    except Refusal as refusal:
        print("error: " + refusal.code + "; nothing was forwarded")
        return 1
    except Exception:
        print("error: pcap_source_failed; nothing was forwarded")
        return 1
    print("zeek_replay: matched reviewed conn.log; payload_sentinel: not run")
    return hand_off(args.catalog_id, args.api_port)


if __name__ == "__main__":
    sys.exit(main())
