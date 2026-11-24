"""TOTP, vault and QR primitives (F6; ADR-0052). Synthetic secrets only."""

from uuid import uuid4

import pytest
from mediguard_api.mfa import qr, totp
from mediguard_api.mfa.vault import MfaVault, VaultError

RFC_SECRET = b"12345678901234567890"


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924")],
)
def test_rfc_6238_vectors(seconds, expected):
    assert totp.code_for(RFC_SECRET, totp.step_at(seconds)) == expected


def test_window_replay_and_shape_rules():
    step = 1_000_000
    code = totp.code_for(RFC_SECRET, step)
    assert totp.verify(RFC_SECRET, code, step, None) == step
    assert totp.verify(RFC_SECRET, code, step + 1, None) == step
    assert totp.verify(RFC_SECRET, code, step - 1, None) == step
    assert totp.verify(RFC_SECRET, code, step + 2, None) is None
    assert totp.verify(RFC_SECRET, code, step - 2, None) is None
    assert totp.verify(RFC_SECRET, code, step, step) is None
    assert totp.verify(RFC_SECRET, code, step, step + 5) is None
    assert totp.verify(RFC_SECRET, code, step, step - 1) == step
    for bad in ("", "12345", "1234567", "12345a", " 123456", "١٢٣٤٥٦"):
        assert totp.verify(RFC_SECRET, bad, step, None) is None


def test_provisioning_uri_is_encoded():
    uri = totp.provisioning_uri(RFC_SECRET, "a b&c@lab", "MediGuard Lab")
    assert uri.startswith("otpauth://totp/MediGuard%20Lab%3Aa%20b%26c%40lab?secret=")
    assert "&digits=6&period=30" in uri and "algorithm=SHA1" in uri


def test_recovery_codes_normalise_and_reject_lookalikes():
    code = totp.new_recovery_code()
    assert len(code) == 11 and code[5] == "-"
    assert totp.normalize_recovery_code(code.lower()) == code.replace("-", "")
    assert totp.normalize_recovery_code(code.replace("-", " ")) is not None
    assert totp.normalize_recovery_code("ABCDE-0ABCD") is None
    assert totp.normalize_recovery_code("short") is None


def test_vault_roundtrip_binding_and_tamper():
    vault = MfaVault("k" * 40)
    tenant, user = uuid4(), uuid4()
    sealed = vault.seal(RFC_SECRET, tenant, user)
    assert sealed.startswith("v2.") and RFC_SECRET.hex() not in sealed
    assert vault.open(sealed, tenant, user) == RFC_SECRET
    assert vault.seal(RFC_SECRET, tenant, user) != sealed
    with pytest.raises(VaultError):
        vault.open(sealed, uuid4(), user)
    with pytest.raises(VaultError):
        vault.open(sealed, tenant, uuid4())
    with pytest.raises(VaultError):
        MfaVault("j" * 40).open(sealed, tenant, user)
    flipped = sealed[:-2] + ("AA" if not sealed.endswith("AA") else "BB")
    with pytest.raises(VaultError):
        vault.open(flipped, tenant, user)
    for malformed in ("", "v3.abcd", "v1.", "v1.!!!!", "v1." + "A" * 5000, "v2.", "v2.!!!!"):
        with pytest.raises(VaultError):
            vault.open(malformed, tenant, user)
    assert "k" * 40 not in repr(vault) and "k" * 40 not in str(vault)


def test_vault_refuses_a_short_key_and_oversize_plaintext():
    with pytest.raises(ValueError, match="too short"):
        MfaVault("short")
    vault = MfaVault("k" * 40)
    with pytest.raises(ValueError):
        vault.seal(b"", uuid4(), uuid4())
    with pytest.raises(ValueError):
        vault.seal(b"x" * 2000, uuid4(), uuid4())


def test_reed_solomon_matches_the_published_vector():
    data = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17]
    assert qr.reed_solomon_remainder(data, 10) == [196, 35, 39, 119, 235, 215, 231, 226, 93, 23]


def test_qr_structure_and_bounds():
    rows = qr.encode(totp.provisioning_uri(RFC_SECRET, "admin", "MediGuard Lab"))
    size = len(rows)
    assert size in {21 + 4 * k for k in range(0, 15)} and all(len(r) == size for r in rows)
    finder = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        assert [rows[top + y][left : left + 7] for y in range(7)] == finder
    assert all(rows[6][x] == ("1" if x % 2 == 0 else "0") for x in range(8, size - 8))
    assert rows[size - 8][8] == "1"  # the fixed dark module
    assert qr.encode("x") == qr.encode("x")
    with pytest.raises(ValueError):
        qr.encode("")
    with pytest.raises(ValueError):
        qr.encode("x" * 401)
