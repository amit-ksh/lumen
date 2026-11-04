from scripts.secret_filters import is_package_integrity


def test_only_pnpm_sha512_integrity_is_excluded() -> None:
    checksum = 'integrity: "sha512-' + "A" * 86 + '=="'
    assert is_package_integrity("pnpm-lock.yaml", checksum)
    assert not is_package_integrity("credentials.yaml", checksum)
    assert not is_package_integrity("pnpm-lock.yaml", 'token: "' + "A" * 86 + '=="')
    assert not is_package_integrity("pnpm-lock.yaml", checksum + ' token: "secret"')
