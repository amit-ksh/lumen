import pytest

from scripts.check_secrets import COMMAND_LIMIT, _command_size, _scan_batches
from scripts.secret_filters import is_fixture_checksum, is_package_integrity, is_review_identity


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
