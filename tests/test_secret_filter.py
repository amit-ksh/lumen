import pytest

from scripts.check_secrets import COMMAND_LIMIT, _command_size, _scan_batches
from scripts.secret_filters import (
    is_fixture_checksum,
    is_generated_validator_property,
    is_package_integrity,
    is_pinned_digest,
    is_pinned_spec_digest,
    is_review_identity,
)


def test_only_pnpm_sha512_integrity_is_excluded() -> None:
    checksum = 'integrity: "sha512-' + "A" * 86 + '=="'
    assert is_package_integrity("pnpm-lock.yaml", checksum)
    assert not is_package_integrity("credentials.yaml", checksum)
    assert not is_package_integrity("pnpm-lock.yaml", 'token: "' + "A" * 86 + '=="')
    assert not is_package_integrity("pnpm-lock.yaml", checksum + ' token: "secret"')


def test_only_named_checksum_fields_in_the_exact_reviewed_manifest_are_excluded() -> None:
    path = "data/fixtures/zeek-9.0.1/manifest.json"
    checksum = '  "input_sha256": "' + "a" * 64 + '",'
    assert is_fixture_checksum(path, checksum)
    for other in ["credentials.json", "other/manifest.json", "data/fixtures/other/manifest.json"]:
        assert not is_fixture_checksum(other, checksum)
    assert not is_fixture_checksum(path, checksum.replace("input_sha256", "token"))
    assert not is_fixture_checksum(path, checksum + ' "token": "secret"')
    assert not is_fixture_checksum(path, checksum.replace("a" * 64, "a" * 63))


@pytest.mark.parametrize(
    "filename,key,width",
    [
        ("compile-input-candidate-review.json", "commit", 40),
        ("embedded-sbom-candidate-review.json", "base_repository_commit", 40),
        ("runtime-source-candidate-review.json", "input_sha256", 64),
    ],
)
def test_only_named_public_identity_fields_in_exact_review_records_are_excluded(
    filename, key, width
):
    path = "infra/zeek/" + filename
    line = '  "' + key + '": "' + "a" * width + '",'
    assert is_review_identity(path, line)
    assert not is_review_identity("other/" + filename, line)
    assert not is_review_identity(path, line.replace(key, "api_key"))
    assert not is_review_identity(path, line.replace("a" * width, "a" * (width - 1)))
    assert not is_review_identity(path, line + ' "token": "private"')


def test_only_the_observed_public_source_filename_is_excluded():
    # pragma: allowlist nextline secret -- exact public source filename fixture
    line = '  "path": "zeek/auxil/prometheus-cpp/WORKSPACE",'
    assert is_review_identity("infra/zeek/source.lock.json", line)
    assert not is_review_identity("other/source.lock.json", line)
    assert not is_review_identity("infra/zeek/source.lock.json", line.replace("path", "token"))
    assert not is_review_identity(
        "infra/zeek/source.lock.json", line.replace("WORKSPACE", "PRIVATE")
    )
    assert not is_review_identity("infra/zeek/source.lock.json", line + ' "token": "private"')


def test_secret_scan_batches_preserve_all_quoted_paths():
    command = ["python", "-m", "detect_secrets", "scan", "--"]
    paths = ["docs/review log " + ("\U0001f4c1" * 30) + f"/{i}.md" for i in range(800)]
    batches = list(_scan_batches(command, paths))
    assert _command_size(command + paths) > 32_767
    assert all(batch[: len(command)] == command for batch in batches)
    assert all(_command_size(batch) <= COMMAND_LIMIT for batch in batches)
    assert [path for batch in batches for path in batch[len(command) :]] == paths


def test_only_named_digest_fields_in_reviewed_catalogs_and_golden_are_excluded():
    base = "packages/contracts/src/mediguard_contracts/fixtures/"
    digest = "a" * 64
    for catalog in ("dns-v1", "identity-v1", "pcap-v1"):
        path = base + catalog + "/catalog.json"
        for key in ("sha256", "digest", "profile_sha256", "pcap_sha256"):
            assert is_pinned_digest(path, f'    "{key}": "{digest}",')
        assert not is_pinned_digest(path, f'    "token": "{digest}",')
        assert not is_pinned_digest(path, f'    "sha256": "{digest[:63]}",')
        assert not is_pinned_digest(path, f'    "sha256": "{digest}", "token": "x"')
    assert not is_pinned_digest(base + "other-v1/catalog.json", f'"sha256": "{digest}"')
    assert not is_pinned_digest("other/catalog.json", f'"sha256": "{digest}"')
    golden = "tests/integration/golden/netsys_0043.json"
    assert is_pinned_digest(golden, f'  "spec_sha256": "{digest}",')
    assert is_pinned_digest(golden, f'  "EvidenceFact": "{digest}"')
    assert not is_pinned_digest(golden, f'  "api_key": "{digest}",')
    assert not is_pinned_digest("tests/integration/golden/other.json", f'"spec_sha256": "{digest}"')


def test_only_the_generated_secret_ref_property_check_is_excluded():
    path = "apps/web/src/lib/api/generated/validators.cjs"
    # pragma: allowlist nextline secret
    line = '        if (typeof data.client_secret_ref !== "string") {'
    assert is_generated_validator_property(path, line)
    assert not is_generated_validator_property("other/validators.cjs", line)
    assert not is_generated_validator_property(path, line.replace("client_secret_ref", "password"))
    # pragma: allowlist nextline secret
    assert not is_generated_validator_property(path, 'client_secret = "abcdefgh12345678"')


def test_only_bare_spec_digests_in_the_three_pinned_regression_tests_are_excluded():
    digest = "a" * 64
    for path in (
        "apps/api/tests/test_signal_catalog.py",
        "apps/api/tests/test_dns_rule.py",
        "packages/contracts/tests/test_dns.py",
    ):
        assert is_pinned_spec_digest(path, f'    "NET-001": "{digest}",')
        assert is_pinned_spec_digest(path, f'PINNED_DNS_DIGEST = "{digest}"')
        assert is_pinned_spec_digest(path, f'        "{digest}"')
        assert not is_pinned_spec_digest(path, f'    "token": "{digest}",')
        assert not is_pinned_spec_digest(path, f'SECRET = "{digest}"x')
        assert not is_pinned_spec_digest(path, f'    "NET-001": "{digest[:63]}",')
        assert not is_pinned_spec_digest(path, f'"{digest}", "x"')
    assert not is_pinned_spec_digest("apps/api/tests/test_other.py", f'"{digest}"')
