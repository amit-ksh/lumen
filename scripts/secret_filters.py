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


def is_review_identity(filename: str, line: str) -> bool:
    reviewed = Path(__file__).resolve().parents[1] / "infra/zeek"
    target = Path(filename).resolve()
    if target == reviewed / "source.lock.json":
        # pragma: allowlist nextline secret -- exact public source filename, not a credential
        return bool(re.fullmatch(r'\s*"path": "zeek/auxil/prometheus-cpp/WORKSPACE",?\s*', line))
    fields = {
        "compile-input-candidate-review.json": ("commit", 40),
        "embedded-sbom-candidate-review.json": ("base_repository_commit", 40),
        "runtime-source-candidate-review.json": ("input_sha256", 64),
    }
    if target.parent != reviewed or target.name not in fields:
        return False
    field, width = fields[target.name]
    return bool(re.fullmatch(r'\s*"' + field + r'": "[a-f0-9]{' + str(width) + r'}",?\s*', line))
