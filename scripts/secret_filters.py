"""Narrow filters for package integrity and named reviewed fixture checksums."""

import re
from pathlib import Path


def is_package_integrity(filename: str, line: str) -> bool:
    return Path(filename).name == "pnpm-lock.yaml" and bool(
        re.fullmatch(r'integrity: "sha512-[A-Za-z0-9+/]{86}=="', line)
    )


def is_fixture_checksum(filename: str, line: str) -> bool:
    target = Path(__file__).resolve().parents[1] / "data/fixtures/zeek-9.0.1/manifest.json"
    return Path(filename).resolve() == target and bool(
        re.fullmatch(r'\s*"(?:profile|generator|input|output)_sha256": "[a-f0-9]{64}",?\s*', line)
    )
