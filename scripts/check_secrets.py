"""Run the standard scanner on tracked/nonignored source without printing values."""

import json
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMAND_LIMIT = 16_000


def _scan_batches(command: list[str], paths: list[str]) -> Iterator[list[str]]:
    # CreateProcess limits the quoted command line to 32,767 UTF-16 units.
    prefix_size = _command_size(command)
    batch: list[str] = []
    size = prefix_size
    for path in paths:
        argument_size = 1 + _command_size([path])
        if batch and size + argument_size > COMMAND_LIMIT:
            yield [*command, *batch]
            batch = []
            size = prefix_size
        batch.append(path)
        size += argument_size
    if batch:
        yield [*command, *batch]


def _command_size(arguments: list[str]) -> int:
    return len(subprocess.list2cmdline(arguments).encode("utf-16-le")) // 2


def main() -> int:
    files = (
        subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        )
        .stdout.decode()
        .split("\0")
    )
    paths = [
        name for name in files if name and not name.endswith((".mp4", ".woff2", ".png", ".ico"))
    ]
    command = [
        sys.executable,
        "-m",
        "detect_secrets",
        "scan",
        "--no-verify",
        "--filter",
        "scripts.secret_filters.is_package_integrity",
        "--filter",
        "scripts.secret_filters.is_fixture_checksum",
        "--filter",
        "scripts.secret_filters.is_review_identity",
        "--filter",
        "scripts.secret_filters.is_pinned_digest",
        "--filter",
        "scripts.secret_filters.is_pinned_spec_digest",
        "--filter",
        "scripts.secret_filters.is_generated_validator_property",
        "--",
    ]
    findings: dict[str, list[dict[str, str | int]]] = {}
    for batch in _scan_batches(command, paths):
        result = subprocess.run(
            batch,
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            print("error: secret_scanner_failed")
            return 1
        findings.update(json.loads(result.stdout).get("results", {}))
    print(f"files_scanned: {len(paths)}")
    print(f"findings: {sum(len(rows) for rows in findings.values())}")
    displayed = 0
    for filename, rows in findings.items():
        for row in rows:
            if displayed < 20:
                print(f"finding: {filename}:{row['line_number']} ({row['type']})")
            displayed += 1
    if displayed > 20:
        print('help: "Showing 20 locations; fix and rerun for remaining findings."')
    return int(bool(findings))


if __name__ == "__main__":
    raise SystemExit(main())
