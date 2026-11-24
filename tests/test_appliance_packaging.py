"""Structured checks of the appliance packaging (F12; ADR-0058). Local lab; HA/fleet gated.

These run natively on any OS. `systemd-analyze verify` and shellcheck run only when present, or
through `infra/appliance/container-lint.sh` in a Linux container (see the c021 checkpoint).
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

APPLIANCE = Path(__file__).resolve().parents[1] / "infra" / "appliance"
UNITS = sorted((APPLIANCE / "systemd").glob("*.service"))
REQUIRED = {
    "NoNewPrivileges=yes",
    "ProtectSystem=strict",
    "ProtectHome=yes",
    "PrivateTmp=yes",
    "PrivateDevices=yes",
    "ProtectKernelTunables=yes",
    "ProtectKernelModules=yes",
    "ProtectControlGroups=yes",
    "RestrictSUIDSGID=yes",
    "LockPersonality=yes",
    "CapabilityBoundingSet=",
}
FORBIDDEN_RUN_FLAGS = ("--privileged", "--network=host", "--net=host", "--cap-add", "--pid=host")


def sections(text: str) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    current = ""
    for line in text.splitlines():
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1]
            result[current] = []
        elif current and line.strip():
            result[current].append(line)
    return result


def test_the_four_expected_units_exist() -> None:
    assert [u.name for u in UNITS] == [
        "mediguard-api.service",
        "mediguard-forwarder.service",
        "mediguard-worker.service",
        "mediguard-zeek-replay.service",
    ]


@pytest.mark.parametrize("unit", UNITS, ids=lambda p: p.name)
def test_units_are_hardened_unprivileged_and_not_live(unit: Path) -> None:
    text = unit.read_text(encoding="utf-8")
    service = set(sections(text)["Service"])
    assert REQUIRED <= service, sorted(REQUIRED - service)
    assert "User=mediguard" in service
    exec_start = next(line for line in service if line.startswith("ExecStart="))
    assert "--cap-drop=ALL" in exec_start and "--security-opt=no-new-privileges" in exec_start
    assert "--read-only" in exec_start and "--user 65532:65532" in exec_start
    for flag in FORBIDDEN_RUN_FLAGS:
        assert flag not in exec_start
    # Images only through digest-pinned variables, never a literal tag.
    assert re.search(r"\$\{MEDIGUARD_(APP|ZEEK)_IMAGE\}", exec_start)
    assert "NET_RAW" not in text and "NET_ADMIN" not in text and "AF_PACKET" not in text
    assert "--publish" not in exec_start or "--publish 127.0.0.1:" in exec_start


def test_zeek_replay_is_offline_only() -> None:
    text = (APPLIANCE / "systemd" / "mediguard-zeek-replay.service").read_text(encoding="utf-8")
    assert "--network=none" in text
    assert "-r /input.pcap" in text
    assert re.search(r"zeek -b -r ", text) and " -i " not in text
    assert 'test "${MEDIGUARD_CAPTURE_MODE}" = "pcap_replay"' in text
    assert "source=/var/lib/mediguard/replay/input.pcap,target=/input.pcap,readonly" in text


def test_forwarder_refuses_live_capture_mode() -> None:
    text = (APPLIANCE / "systemd" / "mediguard-forwarder.service").read_text(encoding="utf-8")
    assert 'test "${MEDIGUARD_CAPTURE_MODE}" != "live"' in text


def test_env_example_has_only_references_and_declared_capture() -> None:
    env = (APPLIANCE / "mediguard.env.example").read_text(encoding="utf-8")
    values = dict(
        line.split("=", 1) for line in env.splitlines() if line and not line.startswith("#")
    )
    assert values["MEDIGUARD_CAPTURE_MODE"] in {"fixture", "pcap_replay"}
    for name, value in values.items():
        if re.search(r"(PASSWORD|SECRET|TOKEN|KEY)", name) and not name.endswith("_FILE"):
            assert name.endswith("_REF") and re.match(r"^(env|file):", value), name
    assert values["AI_ENABLED"] == "false"


def test_images_are_pinned_by_digest() -> None:
    pin = re.compile(r"@sha256:[0-9a-f]{64}")
    for line in (APPLIANCE / "images.env.example").read_text().splitlines():
        if line.startswith("MEDIGUARD_"):
            assert pin.search(line)
    froms = [
        line
        for line in (APPLIANCE / "Dockerfile.appliance").read_text().splitlines()
        if line.startswith("FROM ")
    ]
    assert froms and all(pin.search(line) for line in froms)
    dockerfile = (APPLIANCE / "Dockerfile.appliance").read_text()
    assert "USER 65532:65532" in dockerfile and "MEDIGUARD_CAPTURE_MODE=pcap_replay" in dockerfile


def test_install_script_guards() -> None:
    script = (APPLIANCE / "install.sh").read_text(encoding="utf-8")
    assert script.startswith("#!/bin/sh\n") and "set -eu" in script
    assert "fixture | pcap_replay" in script
    assert "sha256:[0-9a-f]{64}" in script
    assert "systemctl enable" not in script and "systemctl start" not in script
    assert "openssl" not in script and "/dev/urandom" not in script  # never generates secrets


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck not installed")
def test_shellcheck_install_script() -> None:
    subprocess.run(["shellcheck", "-s", "sh", str(APPLIANCE / "install.sh")], check=True)
