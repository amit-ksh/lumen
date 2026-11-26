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


_CATALOG_FIELDS = r"(?:sha256|digest|profile_sha256|pcap_sha256)"


def is_pinned_digest(filename: str, line: str) -> bool:
    """Public sha256 pins in the reviewed synthetic fixture catalogs and golden spec hashes."""
    root = Path(__file__).resolve().parents[1]
    target = Path(filename).resolve()
    catalogs = root / "packages/contracts/src/mediguard_contracts/fixtures"
    golden = root / "tests/integration/golden/netsys_0043.json"
    if (
        target.name == "catalog.json"
        and target.parent.parent == catalogs
        and target.parent.name in {"dns-v1", "identity-v1", "pcap-v1"}
    ):
        key = _CATALOG_FIELDS
    elif target == golden:
        key = r"(?:spec_sha256|[A-Z][A-Za-z]+)"
    else:
        return False
    return bool(re.fullmatch(r'\s*"' + key + r'": "[a-f0-9]{64}",?\s*', line))


def is_generated_validator_property(filename: str, line: str) -> bool:
    """Generated schema check on a `*_secret_ref` property name; it holds no value."""
    target = Path(filename).resolve()
    expected = Path(__file__).resolve().parents[1] / "apps/web/src/lib/api/generated/validators.cjs"
    return target == expected and bool(
        # pragma: allowlist nextline secret
        re.fullmatch(r'\s*if \(typeof data\.client_secret_ref !== "string"\) \{\s*', line)
    )


_SPEC_DIGEST_TESTS = {
    "apps/api/tests/test_signal_catalog.py",
    "apps/api/tests/test_dns_rule.py",
    "packages/contracts/tests/test_dns.py",
}


def is_pinned_spec_digest(filename: str, line: str) -> bool:
    """Pinned detection-rule SPEC sha256 values in the three reviewed regression tests."""
    root = Path(__file__).resolve().parents[1]
    target = Path(filename).resolve()
    if target not in {root / name for name in _SPEC_DIGEST_TESTS}:
        return False
    return bool(re.fullmatch(r'\s*(?:"[A-Z]+-[0-9]{3}": |[A-Z_]+ = )?"[a-f0-9]{64}",?\s*', line))
