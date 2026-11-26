"""Sensor certificate primitives, the signed proxy header and the MFA seal formats (F7; ADR-0053).

Synthetic keys generated in memory; nothing here touches a network or a database.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
from cryptography.x509.oid import NameOID
from mediguard_api.mfa.vault import MfaVault, VaultError
from mediguard_api.sensors import pki
from mediguard_api.sensors.mtls import SensorMtls, sign_client_headers

from scripts.lab_ca import create

SHA256 = hashes.SHA256()
NOW = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
KEY = b"k" * 40


def csr_pem(key, digest=SHA256, cn="anything") -> str:
    request = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
        .sign(key, digest)
    )
    return request.public_bytes(serialization.Encoding.PEM).decode()


@pytest.fixture(scope="module")
def ca(tmp_path_factory) -> pki.IssuingCa:
    directory = tmp_path_factory.mktemp("pki")
    create(directory / "lab", NOW)
    lab = directory / "lab"
    return pki.IssuingCa(
        (lab / "issuing-chain.pem").read_bytes(), (lab / "issuing-ca.key").read_bytes()
    )


def test_lab_ca_issues_a_client_certificate_from_a_p256_csr(ca) -> None:
    key = ec.generate_private_key(ec.SECP256R1())
    csr, info = pki.parse_csr(csr_pem(key, cn="evil-other-sensor"))
    issued = pki.issue_certificate(ca, csr, info, "fixture-sensor-a", NOW, 30)
    certificate = x509.load_pem_x509_certificate(issued.pem.encode())
    assert info.key_algorithm == "ec-p256" and issued.key_algorithm == "ec-p256"
    # The CSR subject is never copied; the label is the server's choice.
    assert (
        certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
        == "fixture-sensor-a"
    )
    assert certificate.issuer == ca.certificate.subject
    assert issued.fingerprint == pki.fingerprint_of(certificate)
    assert issued.not_before == NOW - pki.BACKDATE
    assert issued.not_after == NOW - pki.BACKDATE + timedelta(days=30)
    usage = certificate.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert [item.dotted_string for item in usage] == ["1.3.6.1.5.5.7.3.2"]
    assert certificate.extensions.get_extension_for_class(x509.BasicConstraints).value.ca is False


def test_lab_ca_accepts_p384_and_rsa_3072_and_caps_validity(ca) -> None:
    for key, algorithm in (
        (ec.generate_private_key(ec.SECP384R1()), "ec-p384"),
        (rsa.generate_private_key(65537, 3072), "rsa-3072"),
    ):
        csr, info = pki.parse_csr(csr_pem(key, hashes.SHA384()))
        assert info.key_algorithm == algorithm
    with pytest.raises(pki.PkiError, match="validity_invalid"):
        pki.issue_certificate(ca, csr, info, "fixture-sensor-a", NOW, 366)
    with pytest.raises(pki.PkiError, match="validity_invalid"):
        pki.issue_certificate(ca, csr, info, "fixture-sensor-a", NOW, 0)


def test_weak_or_unsupported_csrs_are_refused() -> None:
    cases = {
        "csr_key_not_allowed": [
            ec.generate_private_key(ec.SECP521R1()),
            ec.generate_private_key(ec.SECP256K1()),
            rsa.generate_private_key(65537, 2048),
        ],
    }
    for reason, keys in cases.items():
        for key in keys:
            with pytest.raises(pki.PkiError, match=reason):
                pki.parse_csr(csr_pem(key))
    with pytest.raises(pki.PkiError, match="csr_(key_not_allowed|weak_signature)"):
        pki.parse_csr(csr_pem(ed25519.Ed25519PrivateKey.generate(), None))  # type: ignore[arg-type]


def test_malformed_oversize_and_tampered_csrs_are_refused() -> None:
    good = csr_pem(ec.generate_private_key(ec.SECP256R1()))
    for bad in ("", "not pem", good[:-30], good + good, "x" * 5000):
        with pytest.raises(pki.PkiError):
            pki.parse_csr(bad)
    tampered = good.splitlines()
    tampered[3] = tampered[3][:-4] + ("AAAA" if not tampered[3].endswith("AAAA") else "BBBB")
    with pytest.raises(pki.PkiError):
        pki.parse_csr("\n".join(tampered) + "\n")
    # An oversize RSA key is also refused even if the PEM would fit.
    with pytest.raises(pki.PkiError):
        pki.parse_csr(csr_pem(rsa.generate_private_key(65537, 4096)) + "A" * 3000)


def test_ca_loading_refuses_a_mismatched_key_and_a_non_ca(tmp_path, ca) -> None:
    create(tmp_path / "other", NOW)
    other_key = (tmp_path / "other" / "issuing-ca.key").read_bytes()
    with pytest.raises(pki.PkiError, match="ca_invalid"):
        pki.IssuingCa(ca.chain_pem.encode(), other_key)
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    csr, info = pki.parse_csr(csr_pem(leaf_key))
    leaf = pki.issue_certificate(ca, csr, info, "fixture-sensor-a", NOW, 10).pem.encode()
    leaf_key_pem = leaf_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    with pytest.raises(pki.PkiError, match="ca_invalid"):
        pki.IssuingCa(leaf, leaf_key_pem)
    assert "BEGIN" not in repr(ca)


def request_for(peer: str, headers: dict[str, str], method="POST", path="/api/v1/sensor/heartbeat"):
    return SimpleNamespace(
        client=SimpleNamespace(host=peer),
        headers=headers,
        method=method,
        url=SimpleNamespace(path=path),
    )


def signed(fingerprint: str, stamp: int, key: bytes = KEY, **kw) -> dict[str, str]:
    return {
        "x-mediguard-client-fingerprint": fingerprint,
        "x-mediguard-client-timestamp": str(stamp),
        "x-mediguard-client-signature": sign_client_headers(
            key,
            fingerprint,
            stamp,
            kw.get("method", "POST"),
            kw.get("path", "/api/v1/sensor/heartbeat"),
        ),
    }


def test_header_is_trusted_only_from_the_configured_proxy_with_a_valid_signature() -> None:
    mtls = SensorMtls(mode="required", proxy_key=KEY)
    fingerprint = "ab" * 32
    stamp = int(NOW.timestamp())
    good = signed(fingerprint, stamp)
    assert mtls.verified_fingerprint(request_for("127.0.0.1", good), NOW) == fingerprint
    # A non-proxy peer forging a perfectly signed header is ignored.
    assert mtls.verified_fingerprint(request_for("10.1.2.3", good), NOW) is None
    assert mtls.verified_fingerprint(request_for("::1", good), NOW) is None
    # Bad signature, wrong key, other method or path, malformed fields, stale or future stamps.
    forged = {**good, "x-mediguard-client-signature": "0" * 64}
    assert mtls.verified_fingerprint(request_for("127.0.0.1", forged), NOW) is None
    other_key = signed(fingerprint, stamp, b"j" * 40)
    assert mtls.verified_fingerprint(request_for("127.0.0.1", other_key), NOW) is None
    assert mtls.verified_fingerprint(request_for("127.0.0.1", good, method="GET"), NOW) is None
    assert mtls.verified_fingerprint(request_for("127.0.0.1", good, path="/api/v1/x"), NOW) is None
    swapped = {**good, "x-mediguard-client-fingerprint": "cd" * 32}
    assert mtls.verified_fingerprint(request_for("127.0.0.1", swapped), NOW) is None
    for bad in ("", "abc", "AB" * 32, "ab" * 33):
        assert (
            mtls.verified_fingerprint(
                request_for("127.0.0.1", {**good, "x-mediguard-client-fingerprint": bad}), NOW
            )
            is None
        )
    old = signed(fingerprint, stamp - 31)
    future = signed(fingerprint, stamp + 31)
    assert mtls.verified_fingerprint(request_for("127.0.0.1", old), NOW) is None
    assert mtls.verified_fingerprint(request_for("127.0.0.1", future), NOW) is None
    for stamp_text in ("", "-1", "1e3", "9" * 20, "١٢٣"):
        assert (
            mtls.verified_fingerprint(
                request_for("127.0.0.1", {**good, "x-mediguard-client-timestamp": stamp_text}), NOW
            )
            is None
        )
    # No key configured: nothing is ever trusted.
    assert SensorMtls().verified_fingerprint(request_for("127.0.0.1", good), NOW) is None
    # A configured proxy address that is not loopback is never trusted.
    remote = SensorMtls(mode="required", proxy_key=KEY, proxy_peer="10.1.2.3")
    assert remote.verified_fingerprint(request_for("10.1.2.3", good), NOW) is None


def test_mfa_seal_writes_aes_gcm_v2_and_reads_the_legacy_v1_format() -> None:
    vault = MfaVault("k" * 40)
    tenant, user = uuid4(), uuid4()
    secret = b"0123456789abcdef0123"  # pragma: allowlist secret
    new = vault.seal(secret, tenant, user)
    old = vault.seal_v1_for_tests(secret, tenant, user)
    assert new.startswith("v2.") and old.startswith("v1.")
    assert vault.open(new, tenant, user) == secret == vault.open(old, tenant, user)
    assert not vault.needs_reseal(new) and vault.needs_reseal(old)
    assert vault.seal(secret, tenant, user) != new
    for sealed in (new, old):
        with pytest.raises(VaultError):
            vault.open(sealed, uuid4(), user)
        with pytest.raises(VaultError):
            vault.open(sealed, tenant, uuid4())
        with pytest.raises(VaultError):
            MfaVault("j" * 40).open(sealed, tenant, user)
        flipped = sealed[:-2] + ("AA" if not sealed.endswith("AA") else "BB")
        with pytest.raises(VaultError):
            vault.open(flipped, tenant, user)
    # A v1 body relabelled v2 (or the reverse) never authenticates.
    with pytest.raises(VaultError):
        vault.open("v2." + old[3:], tenant, user)
    with pytest.raises(VaultError):
        vault.open("v1." + new[3:], tenant, user)
    for malformed in ("", "v3.abcd", "v2.", "v2.!!!!", "v2." + "A" * 5000, "v1.", "v2.AAAA"):
        with pytest.raises(VaultError):
            vault.open(malformed, tenant, user)
