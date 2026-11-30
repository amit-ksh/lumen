import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Never
from uuid import UUID

from lumen_contracts.fixture_catalog import ApprovedFixture, reviewed_input
from lumen_contracts.pcap_catalog import ApprovedPcap, pcap_catalog, reviewed_pcap_input
from lumen_runtime.durable import exclusive_state
from lumen_runtime.private_files import (
    _no_link,
    ensure_private_directory,
    read_private,
    write_private_once,
)
from pydantic import SecretStr

from lumen_forwarder.engine import Forwarder
from lumen_forwarder.errors import ForwarderError
from lumen_forwarder.qnx_tap import TapInput, load_tap
from lumen_forwarder.state import Store, unique_json
from lumen_forwarder.tls import tls_client, tls_files
from lumen_forwarder.transport import Transport


class SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        self.print_usage(sys.stderr)
        self.exit(2, "error: invalid_arguments\n")


def make_transport(args: argparse.Namespace, token: str) -> Transport:
    """Loopback HTTP by default; with all three TLS files, HTTPS to the lab mTLS proxy."""
    files = tls_files(args.tls_ca, args.tls_cert, args.tls_key)
    if files is None:
        return Transport(f"http://127.0.0.1:{args.api_port}", SecretStr(token))
    return Transport(
        f"https://127.0.0.1:{args.api_port}", SecretStr(token), client=tls_client(files)
    )


def main() -> int:
    parser = SafeParser(
        description="Reviewed synthetic fixture metadata, or one sanitized lab tap import by id."
    )
    parser.add_argument("--fixture", default="metadata-v1-normal")
    parser.add_argument(
        "--pcap-catalog",
        help="Reviewed synthetic PCAP catalog id; a packaged Zeek conn.log, never a path",
    )
    parser.add_argument(
        "--dns-fixture",
        help="Reviewed synthetic DNS fixture id (ADR-0047); never a path or capture",
    )
    parser.add_argument(
        "--identity-fixture",
        help="Reviewed synthetic passive identity fixture id (ADR-0048); never a path or capture",
    )
    parser.add_argument(
        "--qnx-tap",
        help="Sanitized QNX lab-tap import id (16 hex) under data/generated/qnx-tap/ (ADR-0065); "
        "never a path. Needs the lab sensor credentials and the server opt-ins.",
    )
    parser.add_argument("--simulation-run-id", type=UUID)
    parser.add_argument("--follow", action="store_true")
    parser.add_argument("--api-port", type=int, default=8000, help="Local API port, 1-65535")
    parser.add_argument("--tls-ca", help="Lab proxy trust bundle (PEM); enables mTLS (ADR-0053)")
    parser.add_argument("--tls-cert", help="Client certificate chain (PEM) issued for this sensor")
    parser.add_argument("--tls-key", help="Client private key (PEM); never printed or sent")
    args = parser.parse_args()
    transport = None
    try:
        if not 1 <= args.api_port <= 65535:
            raise ForwarderError("invalid_api_port")
        root = Path.cwd().resolve()
        if (
            not (root / "AGENTS.md").is_file()
            or not (root / "apps/forwarder/pyproject.toml").is_file()
        ):
            raise ForwarderError("workspace_required")
        if args.qnx_tap is not None and (
            args.dns_fixture is not None
            or args.identity_fixture is not None
            or args.pcap_catalog is not None
        ):
            raise ForwarderError("invalid_arguments")
        if args.dns_fixture is not None:
            return run_dns(root, args)
        if args.identity_fixture is not None:
            return run_identity(root, args)
        pcap = args.pcap_catalog is not None
        input_id = args.pcap_catalog if pcap else args.fixture
        tap = (
            load_tap(root, args.qnx_tap, simulation_run_id=args.simulation_run_id)
            if args.qnx_tap is not None
            else None
        )
        if tap is not None:
            approved: ApprovedFixture | ApprovedPcap | TapInput = tap
        else:
            approved, _ = reviewed_pcap_input(input_id) if pcap else reviewed_input(input_id)
        lab = "qnx-lab" if tap is not None else "local-demo"
        delivery = root / f"data/generated/{lab}/credentials.json"
        for ancestor in [delivery, *delivery.parents]:
            if ancestor == root:
                break
            _no_link(ancestor)
        value = unique_json(read_private(delivery))
        if (
            not isinstance(value, dict)
            or type(value.get("schema_version")) is not int
            or value.get("schema_version") != 1
        ):
            raise ForwarderError("invalid_sensor_credentials")
        token = value.get("sensor_token")
        if not isinstance(token, str) or len(token) != 155 or not token.startswith("mgs1."):
            raise ForwarderError("invalid_sensor_credentials")
        base = root / "data/generated/forwarder"
        ensure_private_directory(base)
        directory = base / (approved.fixture_id + "-" + str(args.simulation_run_id or "canonical"))
        ensure_private_directory(directory)
        path = directory / "connections.jsonl"
        transport = make_transport(args, token)
        with exclusive_state(directory):
            if tap is not None:
                if not path.exists():
                    write_private_once(path, tap.content, max_bytes=2_097_152)
                elif hashlib.sha256(read_private(path, max_bytes=2_097_152)).hexdigest() != (
                    tap.content_sha256
                ):
                    raise ForwarderError("input_changed")
            elif not path.exists() and pcap:
                entry = next(item for item in pcap_catalog().entries if item.catalog_id == input_id)
                assert entry.zeek_output is not None
                from importlib.resources import files

                resource = files("lumen_contracts").joinpath(
                    "fixtures", "pcap-v1", entry.zeek_output.file
                )
                with resource.open("rb") as handle:
                    packaged = handle.read(1_048_577)
                if hashlib.sha256(packaged).hexdigest() != approved.content_sha256:
                    raise ForwarderError("reviewed_input_changed")
                write_private_once(path, packaged, max_bytes=1_048_576)
            elif not path.exists():
                # This exact catalog path is reviewed; CLI accepts no file or packet argument.
                from importlib.resources import files

                from lumen_contracts.fixture_catalog import REVIEWED_MANIFESTS, parse_manifest

                for name in REVIEWED_MANIFESTS:
                    resource = files("lumen_contracts").joinpath("fixtures", name)
                    with resource.open("rb") as handle:
                        manifest = parse_manifest(handle.read(262_145))
                    if manifest.fixture_id == approved.fixture_id:
                        source = files("lumen_contracts").joinpath(
                            "fixtures", name.rsplit("/", 1)[0], manifest.input
                        )
                        with source.open("rb") as handle:
                            content = handle.read(2_097_153)
                        if (
                            len(content) > 2_097_152
                            or hashlib.sha256(content).hexdigest() != approved.content_sha256
                        ):
                            raise ForwarderError("reviewed_input_changed")
                        write_private_once(path, content, max_bytes=2_097_152)
                        break
            forwarder = Forwarder(
                transport,
                Store(directory),
                path,
                approved.fixture_id,
                simulation_run_id=args.simulation_run_id,
                reviewed_pcap=pcap,
                tap=tap,
            )
            state = forwarder.pulse(forwarder.start())
            last_pulse = time.monotonic()
            for _ in range(10000):
                if time.monotonic() - last_pulse >= 60:
                    state = forwarder.pulse(state)
                    last_pulse = time.monotonic()
                updated = forwarder.step(state)
                if updated == state:
                    if updated.completion_id is not None:
                        print(
                            json.dumps(
                                {
                                    "status": "complete",
                                    "synthetic_only": True,
                                    "source_session_id": str(updated.source.id),
                                    **({"lab_only": True, "mode": "qnx_lab_tap"} if tap else {}),
                                }
                            )
                        )
                        return 0
                    if not args.follow:
                        print("status: incomplete; checkpoint_retained: true")
                        return 2
                    time.sleep(2)
                state = updated
            raise ForwarderError("step_limit")
    except ForwarderError as exc:
        print("error:", exc.code)
        print("checkpoint_retained: true; external_ai: disabled")
        return 1
    except Exception:
        # No input, credential, URL/header, filesystem error or raw response is echoed.
        print("error: forwarder_halted; checkpoint_retained: true")
        return 1
    finally:
        if transport is not None:
            transport.close()


def run_dns(root: Path, args: argparse.Namespace) -> int:
    """DNS mode: fixture id only, no source session; refused unless the server opted in."""
    from lumen_contracts.dns_catalog import reviewed_dns_input

    from lumen_forwarder.dns_mode import send_dns_fixture

    reviewed_dns_input(args.dns_fixture)
    delivery = root / "data/generated/local-demo/credentials.json"
    for ancestor in [delivery, *delivery.parents]:
        if ancestor == root:
            break
        _no_link(ancestor)
    value = unique_json(read_private(delivery))
    token = value.get("sensor_token") if isinstance(value, dict) else None
    if not isinstance(token, str) or len(token) != 155 or not token.startswith("mgs1."):
        raise ForwarderError("invalid_sensor_credentials")
    transport = make_transport(args, token)
    try:
        result = send_dns_fixture(transport, args.dns_fixture, run_id=args.simulation_run_id)
    finally:
        transport.close()
    print(
        json.dumps(
            {
                "status": "complete",
                "synthetic_only": True,
                "mode": "dns",
                "fixture_id": result.fixture_id,
                "accepted": result.accepted,
                "duplicate": result.duplicate,
                "rejected": result.rejected,
            }
        )
    )
    return 0


def run_identity(root: Path, args: argparse.Namespace) -> int:
    """Identity mode: fixture id only, no source session; refused unless the server opted in."""
    from lumen_contracts.identity_catalog import reviewed_identity_input

    from lumen_forwarder.identity_mode import send_identity_fixture

    reviewed_identity_input(args.identity_fixture)
    delivery = root / "data/generated/local-demo/credentials.json"
    for ancestor in [delivery, *delivery.parents]:
        if ancestor == root:
            break
        _no_link(ancestor)
    value = unique_json(read_private(delivery))
    token = value.get("sensor_token") if isinstance(value, dict) else None
    if not isinstance(token, str) or len(token) != 155 or not token.startswith("mgs1."):
        raise ForwarderError("invalid_sensor_credentials")
    transport = make_transport(args, token)
    try:
        result = send_identity_fixture(
            transport, args.identity_fixture, run_id=args.simulation_run_id
        )
    finally:
        transport.close()
    print(
        json.dumps(
            {
                "status": "complete",
                "synthetic_only": True,
                "mode": "identity",
                "fixture_id": result.fixture_id,
                "accepted": result.accepted,
                "duplicate": result.duplicate,
                "rejected": result.rejected,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
