"""Read-only toolchain/service checks with bounded, secret-free output."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]


def env_value(name: str, default: str) -> str:
    """Per-worktree override from the process environment or the ignored .env file."""
    value = os.environ.get(name)
    if value is None:
        try:
            for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
                key, separator, raw = line.partition("=")
                if separator and key.strip() == name:
                    value = raw.strip()
        except OSError:
            pass
    return value if value and value.isdigit() and 1024 <= int(value) <= 65535 else default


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


def service_ready(url: str, *, web: bool = False) -> bool:
    try:
        with build_opener(ProxyHandler({})).open(url, timeout=5) as response:
            if response.status != 200 or response.geturl() != url:
                return False
            body = response.read(262_145)
            if len(body) > 262_144:
                return False
            if web:
                return (
                    response.headers.get_content_type() == "text/html"
                    and b"<title>MediGuard" in body
                )
            health: object = json.loads(body)
            return response.headers.get_content_type() == "application/json" and health == {
                "status": "ok",
                "stage": "schema",
            }
    except (OSError, URLError, ValueError):
        return False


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
        try:
            from mediguard_api.settings import local_settings

            settings = local_settings(ROOT)
            _ = settings.development_web_port
        except (ImportError, OSError, ValueError):
            print("error: local_web_configuration_invalid")
            return 1
        api = f"http://127.0.0.1:{env_value('MEDIGUARD_API_PORT', '8000')}"
        for name, url in {
            "api_live": f"{api}/health/live",
            "api_ready_schema": f"{api}/health/ready",
            "web": settings.web_origin,
        }.items():
            checks[name] = service_ready(url, web=name == "web")
    for name, passed in checks.items():
        print(f"{name}: {'pass' if passed else 'fail'}")
    print("stage: foundation")
    print(f"result: {'ready' if all(checks.values()) else 'needs_attention'}")
    if not all(checks.values()):
        print('help: "See docs/29-environment-verification.md; no resets are performed."')
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
