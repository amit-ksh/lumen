"""One-command QNX lab pipeline for a chosen simulator mode (`mg.py qnx-demo`, ADR-0065).

Lab only. Runs from Windows and drives the WSL2 QEMU lab VM over its fixed lab ssh port:

  set simulator mode -> open a fresh tap window -> let the simulator run -> close the window
  -> sanitize (header-only) -> Zeek import -> forwarder `--qnx-tap` -> detection worker
  -> read the result back through the authenticated API.

The ssh control channel is kept outside the tap window on purpose: the mode is set before the
window opens and restored after it closes, so the sanitized window holds the simulator's own
traffic and the operator's tcp/22 channel is not part of the evidence. The raw dump that is
closed when a window opens (it holds that earlier control traffic) is discarded unsanitized.
Nothing here captures a real interface, stores a payload, controls a device or sends anything
outside the lab. Preconditions: the API (`mg.py api`), `seed-demo`, `seed-qnx-lab`, the VM started
with `TAP=1`, and the pinned Zeek image present locally.
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from lumen_api.settings import Settings

from scripts import qnx_tap_import

ROOT = Path(__file__).resolve().parents[1]
MODES = ("normal", "new-peer", "new-port", "burst", "unapproved-name")
# Lab-only credentials of the throwaway QEMU guest (docs/qnx-lab-evidence.md); never a real host.
GUEST = "root@127.0.0.1"
GUEST_PORT = "2222"
# pragma: allowlist nextline secret -- documented password of the local throwaway lab VM
GUEST_PASSWORD = os.environ.get("LUMEN_QNX_GUEST_PASSWORD", "lumenlab")
SSH = (
    f"sshpass -p {GUEST_PASSWORD} ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "
    f"-o LogLevel=ERROR -o ConnectTimeout=10 -p {GUEST_PORT} {GUEST}"
)
RAW = re.compile(r"^/home/[a-z0-9_-]+/qnx-vm/tap/raw/\d{8}T\d{6}\.pcap$")
TENANT = "synthetic-lab"
DEVICE_TAG = "DEV-QNX-SIM-01"


class DemoError(Exception):
    pass


def say(message: str) -> None:
    print(message, flush=True)


def wsl(command: str, *, timeout: int = 180) -> str:
    result = subprocess.run(
        ["wsl.exe", "-d", "Ubuntu", "--", "bash", "-lc", command],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        raise DemoError(f"wsl command failed: {command.split()[0]}: {result.stderr.strip()[-300:]}")
    return result.stdout


def guest(command: str) -> str:
    return wsl(f"{SSH} {shlex.quote(command)}")


def rotate() -> tuple[str, str]:
    output = wsl("~/qnx-vm/start-qnx.sh tap-rotate")
    closed = re.search(r"^closed: (\S+)$", output, re.M)
    opened = re.search(r"^open:\s+(\S+)$", output, re.M)
    if not closed or not opened or not RAW.fullmatch(closed.group(1)):
        raise DemoError("tap rotation did not report a lab raw dump")
    return closed.group(1), opened.group(1)


def preflight() -> None:
    if "running" not in wsl("~/qnx-vm/start-qnx.sh status"):
        raise DemoError("QNX VM is not running (TAP=1 ~/qnx-vm/start-qnx.sh start)")
    wsl("test -f ~/qnx-vm/tap/current")
    try:
        guest("cat /dev/lumen-sim")
    except DemoError:
        say("simulator not running in the guest; deploying it (SKIP_BUILD=1, lab root user)")
        root = wsl(f"wslpath -u {shlex.quote(str(ROOT))}").strip()
        wsl(
            f"cd {shlex.quote(root)} && SKIP_BUILD=1 QNX_USER=root QNX_PASS={GUEST_PASSWORD} "
            "qnx/scripts/deploy-and-run.sh --duration 3600",
            timeout=300,
        )


def credentials() -> str:
    path = ROOT / "data" / "generated" / "local-demo" / "credentials.json"
    return str(json.loads(path.read_text(encoding="utf-8"))["passwords"]["admin"])


class Api:
    def __init__(self, port: int) -> None:
        self.client = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=20)
        self.csrf = ""

    def login(self) -> None:
        origin = Settings().web_origin
        response = self.client.post(
            "/api/v1/auth/login",
            headers={"Origin": origin},
            json={"tenant_slug": TENANT, "username": "admin", "password": credentials()},
        )
        if response.status_code != 200:
            raise DemoError("API login failed (is the API up and seed-demo applied?)")
        self.csrf = str(response.json()["csrf_token"])

    def get(self, path: str, **params: str | int | None) -> Any:
        response = self.client.get(path, params={k: v for k, v in params.items() if v is not None})
        if response.status_code != 200:
            raise DemoError(f"read failed: {path} {response.status_code}")
        return response.json()


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)


def summary(api: Api, source_id: str) -> tuple[int, Counter[str], list[dict[str, Any]]]:
    devices = api.get("/api/v1/devices")["items"]
    device = next(d for d in devices if d["asset_tag"] == DEVICE_TAG)
    events = api.get("/api/v1/events", source_session_id=source_id, limit=100)
    resolved = [e for e in events["items"] if e["device_id"] == device["id"]]
    alerts = api.get("/api/v1/alerts", device_id=device["id"], limit=100)["items"]
    return len(resolved), Counter(e["time_quality"] for e in events["items"]), list(alerts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=MODES, default="normal")
    parser.add_argument("--window", type=int, default=40, help="tap window in seconds (10-55)")
    parser.add_argument("--api-port", type=int, default=8011)
    parser.add_argument("--no-worker", action="store_true", help="skip the one-pass worker drain")
    args = parser.parse_args()
    if not 10 <= args.window <= 55 or not 1024 <= args.api_port <= 65535:
        parser.error("window must be 10-55 seconds (burst reverts by itself after 60)")
    try:
        say(f"== lumen-qnx-demo mode={args.mode} (lab only, synthetic, header-only)")
        preflight()
        say(f"== set simulator mode: {args.mode}")
        guest(f"echo {args.mode} > /dev/lumen-sim")
        say(guest("cat /dev/lumen-sim").strip()[:160])
        time.sleep(3)  # let the ssh flow finish before the window opens
        opened_at = datetime.now(UTC).isoformat()
        stale, window = rotate()
        wsl(f"rm -f {shlex.quote(stale)}")  # holds the control channel; never sanitized
        say(f"== tap window open {window.rsplit('/', 1)[-1]} for {args.window}s")
        time.sleep(args.window)
        closed, _ = rotate()
        closed_at = datetime.now(UTC).isoformat()
        say(f"== tap window closed {closed.rsplit('/', 1)[-1]}")
        guest("echo normal > /dev/lumen-sim")
        root = wsl(f"wslpath -u {shlex.quote(str(ROOT))}").strip()
        sanitize = (
            f"cd {shlex.quote(root)} && python3 -m scripts.qnx_tap_sanitize {shlex.quote(closed)}"
        )
        measurement = json.loads(
            wsl(
                f"{sanitize} --measure-clock-offset {shlex.quote(opened_at)} "
                f"{shlex.quote(closed_at)}"
            )
        )
        offset = int(measurement["clock_offset_seconds"])
        method = shlex.quote(measurement["clock_offset_measurement"])
        say(f"== tap clock offset: {offset:+d} s; {measurement['clock_offset_measurement']}")
        out = wsl(
            f"{sanitize} --clock-offset-seconds {offset} --clock-offset-measurement {method} "
            "--out-dir artifacts/qnx-tap/sanitized"
        )
        sanitized = re.search(r"^sanitized: (\S+)$", out, re.M)
        if not sanitized:
            raise DemoError("sanitizer produced no output")
        manifest = json.loads(
            (
                ROOT / sanitized.group(1).replace(".sanitized.pcap", ".sanitized.manifest.json")
            ).read_text(encoding="utf-8")
        )
        say(
            f"== sanitized: packets={manifest['packet_count']} "
            f"payload_bytes={manifest['payload_bytes']} protocols={manifest['protocols']}"
        )
        target = qnx_tap_import.import_capture(ROOT / sanitized.group(1))
        imported = json.loads((target / "import.json").read_text(encoding="utf-8"))
        say(
            f"== zeek import {target.name}: connections={imported['connection_count']} "
            f"ports={imported['responder_ports']}"
        )
        sent = run(
            [
                "uv",
                "run",
                "--locked",
                "--package",
                "lumen-forwarder",
                "python",
                "-m",
                "lumen_forwarder",
                "--qnx-tap",
                target.name,
                "--api-port",
                str(args.api_port),
            ]
        )
        last = (sent.stdout.strip().splitlines() or [""])[-1]
        if sent.returncode or '"complete"' not in last:
            raise DemoError(f"forwarder: {last or sent.stderr.strip()[-200:]}")
        source_id = str(json.loads(last)["source_session_id"])
        say(f"== forwarder complete: source_session_id={source_id}")
        if not args.no_worker:
            drained = run(
                [
                    "uv",
                    "run",
                    "--locked",
                    "--package",
                    "lumen-api",
                    "python",
                    "-m",
                    "lumen_api.detection",
                ]
            )
            if drained.returncode:
                raise DemoError("detection worker pass failed")
            say("== detection worker pass complete")
        api = Api(args.api_port)
        api.login()
        events, quality, alerts = summary(api, source_id)
        say(f"== API: {events} events attributed to '{DEVICE_TAG}' in this import")
        say(f"== API time_quality: {dict(quality)}")
        for alert in alerts:
            say(
                f"   alert {alert['rule_id']} severity={alert['severity']} "
                f"matches={alert['match_count']} :: {alert['title']}"
            )
        if not alerts:
            say("   no alerts for this device (nothing outside its approved baseline)")
        say("Alerts are investigative signals, not confirmed compromise.")
        return 0
    except (DemoError, qnx_tap_import.Refusal, subprocess.TimeoutExpired) as exc:
        say(f"error: {exc if isinstance(exc, DemoError) else type(exc).__name__}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
