"""Run the standard scanner on tracked/nonignored source without printing values."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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
    result = subprocess.run(
        [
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
            *paths,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        print("error: secret_scanner_failed")
        return 1
    report = json.loads(result.stdout)
    findings = report.get("results", {})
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
