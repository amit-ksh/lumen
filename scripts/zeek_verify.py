"""Own an offline, header-only Zeek verification. No input path/interface CLI exists."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict, cast
from uuid import UUID, uuid4, uuid5

from mediguard_contracts.network import (
    SourceContext,
    ZeekConnection,
    normalize_connection,
    parse_connection,
)

from scripts.synthetic_pcap import header_capture, header_matrix_capture

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "infra/zeek"
FIXTURES = ROOT / "data/fixtures/zeek-9.0.1"
ALLOWED_FIELDS = frozenset(
    {
        "ts",
        "uid",
        "id.orig_h",
        "id.orig_p",
        "id.resp_h",
        "id.resp_p",
        "proto",
        "duration",
        "orig_bytes",
        "resp_bytes",
        "conn_state",
        "missed_bytes",
        "history",
        "orig_pkts",
        "resp_pkts",
        "orig_ip_bytes",
        "resp_ip_bytes",
        "ip_proto",
    }
)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def docker(args: list[str], *, timeout: int = 90) -> subprocess.CompletedProcess[str]:
    executable = shutil.which("docker")
    if not executable:
        raise ValueError("docker_required")
    result = subprocess.run(
        [executable, *args], capture_output=True, text=True, timeout=timeout, check=False
    )
    if len(result.stdout) + len(result.stderr) > 262_144:
        raise ValueError("runtime_output_bound")
    return result


class Runtime(TypedDict):
    schema_version: int
    zeek_version: str
    image: str
    platform: str
    platform_manifest: str
    profile: str
    allowed_analyzers: list[str]


class CleanupUnverified(RuntimeError):
    pass


def runtime() -> Runtime:
    config = cast(Runtime, json.loads((POLICY / "runtime.json").read_text()))
    if (
        config["schema_version"] != 1
        or config["zeek_version"] != "9.0.1"
        or config["platform"] != "linux/amd64"
        or config["profile"] != "strict-metadata-v1"
        or not re.fullmatch(r"zeek/zeek:9\.0\.1@sha256:[a-f0-9]{64}", config["image"])
    ):
        raise ValueError("runtime_pin_invalid")
    return config


def container(
    config: Runtime, directory: Path, *, input_file: Path | None, override: str | None = None
) -> subprocess.CompletedProcess[str]:
    token = uuid4().hex
    name = "mg-zeek-" + token
    output = directory / token
    output.mkdir()
    args = [
        "run",
        "--rm",
        "--name",
        name,
        "--label",
        "org.mediguard.verify=" + token,
        "--pull",
        "never",
        "--platform",
        config["platform"],
        "--network",
        "none",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--read-only",
        "--user",
        "65532:65532",
        "--pids-limit",
        "64",
        "--memory",
        "512m",
        "--cpus",
        "1",
        "--ulimit",
        "fsize=8388608:8388608",
        "--env",
        "ZEEK_DNS_FAKE=1",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=16m",
        "--mount",
        f"type=bind,source={POLICY},target=/policy,readonly",
        "--mount",
        f"type=bind,source={output},target=/output",
        "--workdir",
        "/output",
    ]
    if input_file:
        args += ["--mount", f"type=bind,source={input_file},target=/input.pcap,readonly"]
    args += [config["image"], "zeek", "-b"]
    if input_file:
        args += ["-r", "/input.pcap"]
    args += ["/policy/strict.zeek"]
    if override:
        args += ["-e", override]
    try:
        result = docker(args)
        # Only metadata diagnostics are produced by this header-only command.
        (output / "inventory.txt").write_text(result.stdout, encoding="utf-8")
        (output / "diagnostics.txt").write_text(result.stderr, encoding="utf-8")
        return result
    finally:
        inspected = docker(
            [
                "container",
                "inspect",
                "--format",
                '{{index .Config.Labels "org.mediguard.verify"}}',
                name,
            ]
        )
        if inspected.returncode == 0:
            if inspected.stdout.strip() != token:
                raise CleanupUnverified("owned_container_identity_changed")
            if docker(["container", "rm", "--force", name]).returncode:
                raise CleanupUnverified("owned_container_cleanup_failed")
        elif (
            "No such container" not in inspected.stderr and "No such object" not in inspected.stderr
        ):
            raise CleanupUnverified("owned_container_state_unverified")


def inventory(stdout: str, expected: list[str]) -> list[tuple[str, str]]:
    rows = []
    for line in stdout.splitlines():
        if line.startswith("MG_ANALYZER|"):
            _, tag, status = line.split("|")
            if not re.fullmatch(r"AllAnalyzers::[A-Z0-9_]+", tag) or status not in {
                "allowed",
                "disabled",
            }:
                raise ValueError("invalid_analyzer_inventory")
            rows.append((tag, status))
        elif line not in {"MG_STREAM|Conn::LOG", "MG_PROFILE|strict-metadata-v1|9.0.1"}:
            raise ValueError("unexpected_runtime_output")
    if (
        len(rows) != len({tag for tag, _ in rows})
        or len(rows) < 100
        or sorted(tag for tag, status in rows if status == "allowed") != sorted(expected)
        or "MG_STREAM|Conn::LOG" not in stdout
        or "MG_PROFILE|strict-metadata-v1|9.0.1" not in stdout
    ):
        raise ValueError("incomplete_analyzer_inventory")
    return sorted(rows)


def records(raw: bytes, expected_count: int) -> list[ZeekConnection]:
    lines = raw.splitlines()
    if len(raw) > 1_048_576 or len(lines) != expected_count:
        raise ValueError("unexpected_connection_count")
    result = []
    for line in lines:
        if set(json.loads(line)) - ALLOWED_FIELDS:
            raise ValueError("unexpected_connection_field")
        record = parse_connection(line)
        if (
            record.service is not None
            or record.orig_bytes not in {0, None}
            or record.resp_bytes not in {0, None}
        ):
            raise ValueError("unexpected_application_observation")
        result.append(record)
    return sorted(
        result,
        key=lambda item: (
            item.observed_us,
            str(item.origin_ip),
            item.origin_port,
            item.responder_port,
        ),
    )


def fingerprints(rows: list[ZeekConnection], dataset: str) -> list[str]:
    namespace = UUID("35b4e1a0-ec76-4cc3-a51a-8560f9501f24")
    # Internal contract simulation only; these IDs do not authenticate to the API.
    context = SourceContext(
        tenant_id=namespace,
        sensor_id=uuid5(namespace, "sensor"),
        capture_segment_id=uuid5(namespace, "segment"),
        source_session_id=uuid5(namespace, dataset),
        source_type="zeek",
    )
    return [
        normalize_connection(
            row, context, f"{dataset}-{index:03}", event_id=uuid4(), received_at=datetime.now(UTC)
        ).event_fingerprint
        for index, row in enumerate(rows, 1)
    ]


def verify(refresh: bool = False) -> Path:
    config = runtime()
    if "," in str(ROOT):
        raise ValueError("unsupported_mount_path")
    inspected = docker(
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
        raise ValueError("pinned_image_required")
    root = ROOT / "artifacts" / ("zeek-verify-" + uuid4().hex)
    root.mkdir()
    all_inventory = []
    fixture_manifest = {}
    cleanup_safe = True
    try:
        for dataset, content, count in [
            ("header", header_capture(), 1),
            ("matrix", header_matrix_capture(), 7),
        ]:
            path = root / (dataset + ".pcap")
            path.write_bytes(content)
            outputs = []
            parsed = []
            for _ in range(2):
                before = set(root.iterdir())
                result = container(config, root, input_file=path)
                if result.returncode or result.stderr.strip():
                    raise ValueError("strict_replay_failed")
                all_inventory.append(inventory(result.stdout, config["allowed_analyzers"]))
                output = (set(root.iterdir()) - before).pop()
                if {item.name for item in output.iterdir()} != {
                    "conn.log",
                    "inventory.txt",
                    "diagnostics.txt",
                }:
                    raise ValueError("unexpected_output_file")
                raw = (output / "conn.log").read_bytes()
                outputs.append(raw)
                parsed.append(records(raw, count))
            semantic = [row.model_dump(exclude={"uid"}) for row in parsed[0]]
            if semantic != [row.model_dump(exclude={"uid"}) for row in parsed[1]] or fingerprints(
                parsed[0], dataset
            ) != fingerprints(parsed[1], dataset):
                raise ValueError("fresh_replay_changed_facts")
            if [row.uid for row in parsed[0]] == [row.uid for row in parsed[1]]:
                raise ValueError("fresh_uid_control_missing")
            fixture = FIXTURES / (dataset + ".jsonl")
            if refresh:
                FIXTURES.mkdir(exist_ok=True)
                fixture.write_bytes(outputs[0])
            elif semantic != [
                row.model_dump(exclude={"uid"}) for row in records(fixture.read_bytes(), count)
            ]:
                raise ValueError("native_fixture_drift")
            fixture_manifest[dataset] = {
                "input_sha256": digest(content),
                "output_sha256": digest(fixture.read_bytes()),
                "records": count,
                "stable_record_keys": [f"{dataset}-{index:03}" for index in range(1, count + 1)],
            }
        for override, code in [
            ("redef Analyzer::disable_all = F;", "mediguard_profile_configuration_rejected"),
            ("redef dpd_reassemble_first_packets = T;", "mediguard_content_configuration_rejected"),
            (
                "redef Analyzer::requested_analyzers += { AllAnalyzers::ANALYZER_ANALYZER_HTTP };",
                "mediguard_profile_configuration_rejected",
            ),
        ]:
            result = container(config, root, input_file=None, override=override)
            if result.returncode == 0 or code not in result.stderr:
                raise ValueError("negative_startup_control_failed")
        if any(item != all_inventory[0] for item in all_inventory):
            raise ValueError("runtime_inventory_drift")
        manifest = {
            "schema_version": 1,
            "source_type": "zeek",
            "zeek_version": "9.0.1",
            "profile": config["profile"],
            "image": config["image"],
            "platform": config["platform"],
            "profile_sha256": digest((POLICY / "strict.zeek").read_bytes()),
            "generator_sha256": digest((ROOT / "scripts/synthetic_pcap.py").read_bytes()),
            "provenance": (
                "Zeek-generated from fixed synthetic header-only PCAP; no application bytes"
            ),
            "datasets": fixture_manifest,
        }
        manifest_file = FIXTURES / "manifest.json"
        if refresh:
            manifest_file.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        elif json.loads(manifest_file.read_text()) != manifest:
            raise ValueError("reviewed_fixture_manifest_drift")
        proof = {
            **manifest,
            "analyzers": all_inventory[0],
            "negative_startup_controls": 3,
            "application_bytes": 0,
            "payload_sentinel": "not_run_authorization_required",
            "image_identity": inspected.stdout.strip(),
            "fresh_uid_replay_fingerprints": "equal",
        }
        (root / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
        return root
    except CleanupUnverified:
        cleanup_safe = False
        raise
    finally:
        # Only the two exact temporary inputs created above; no recursive/user-file cleanup.
        if cleanup_safe:
            for name in ["header.pcap", "matrix.pcap"]:
                (root / name).unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh-fixtures", action="store_true", help="Review/update generated metadata fixtures"
    )
    args = parser.parse_args()
    try:
        path = verify(args.refresh_fixtures)
    except Exception:
        print("error: zeek_verification_failed; check pinned image/profile and owned diagnostics")
        return 1
    print("zeek_header_verification: passed; proof=" + str(path / "proof.json"))
    print("payload_sentinel: not run; authorization required; live capture remains disabled")
    print("runtime_release: not accepted; see infra/zeek/image-review.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
