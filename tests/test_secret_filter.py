from scripts.secret_filters import is_fixture_checksum, is_package_integrity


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
