"""Owned subprocess and private fixture workspace primitives for process tests."""

import json
import os
import shutil
import subprocess
from pathlib import Path

from mediguard_runtime.private_files import ensure_private_directory, write_private_once


def prepare_cli_workspace(directory: Path, token: str) -> None:
    root = Path.cwd()
    (directory / "AGENTS.md").write_bytes((root / "AGENTS.md").read_bytes())
    manifest = directory / "apps/forwarder/pyproject.toml"
    manifest.parent.mkdir(parents=True)
    manifest.write_bytes((root / "apps/forwarder/pyproject.toml").read_bytes())
    private = directory
    for name in ("data", "generated", "local-demo"):
        private = private / name
        ensure_private_directory(private)
    write_private_once(
        private / "credentials.json",
        json.dumps({"schema_version": 1, "sensor_token": token}).encode(),
    )


def stop_owned_process(process: subprocess.Popen[bytes], environment: dict[str, str]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        # Windows venv launchers have a managed Python child; stop the owned tree.
        taskkill = shutil.which("taskkill", path=environment["PATH"])
        assert taskkill is not None
        result = subprocess.run(
            [taskkill, "/PID", str(process.pid), "/T", "/F"],
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
            check=False,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        # A transport failure can finish the CLI between poll and taskkill.
        assert result.returncode == 0 or process.poll() is not None, (
            "owned_process_tree_did_not_stop"
        )
    else:
        process.kill()
    process.wait(timeout=10)
