"""Read-only toolchain/service checks with bounded, secret-free output."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def check(command: list[str], expected: str | None = None) -> bool:
    executable = shutil.which(command[0])
    if executable is None:
        return False
    try:
        result = subprocess.run(
            [executable, *command[1:]],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and (expected is None or expected in result.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check MediGuard tools; never change host state.")
    parser.add_argument("--services", action="store_true", help="also require local API and web")
    args = parser.parse_args()
    package = json.loads((ROOT / "package.json").read_text())
    local_uv = ROOT / ".tools" / "uv" / "bin" / ("uv.exe" if os.name == "nt" else "uv")
    uv = str(local_uv) if local_uv.exists() else "uv"
    python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    checks = {
        "node": check(["node", "--version"], package["volta"]["node"]),
        "pnpm": check(["pnpm", "--version"], package["volta"]["pnpm"]),
        "git": check(["git", "--version"]),
        "uv": check([uv, "--version"], "0.13.7"),
        "python_runtime": check([str(python), "--version"], "3.13.18"),
        "docker_engine": check(["docker", "info", "--format", "{{.ServerVersion}}"]),
        "compose": check(["docker", "compose", "version"]),
        "local_environment": (ROOT / ".env").exists(),
        "python_lock": (ROOT / "uv.lock").exists(),
        "javascript_lock": (ROOT / "pnpm-lock.yaml").exists(),
    }
    if args.services:
        for name, url in {
            "api_live": "http://127.0.0.1:8000/health/live",
            "api_ready_bootstrap": "http://127.0.0.1:8000/health/ready",
            "web": "http://127.0.0.1:3000",
        }.items():
            try:
                with urlopen(url, timeout=5) as response:
                    checks[name] = response.status == 200
            except (OSError, URLError):
                checks[name] = False
    for name, passed in checks.items():
        print(f"{name}: {'pass' if passed else 'fail'}")
    print("stage: bootstrap")
    print(f"result: {'ready' if all(checks.values()) else 'needs_attention'}")
    if not all(checks.values()):
        print('help: "See docs/29-environment-verification.md; no resets are performed."')
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
