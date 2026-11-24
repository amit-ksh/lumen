"""Certificate handling for sensor mTLS (ADR-0053), built on `cryptography`.

Lab scope: a local issuing CA signs client certificates from administrator-supplied CSRs. The
CSR subject and extensions are never copied into the certificate. The certificate subject is a
display label; tenant and sensor authority come from the database row found by fingerprint.
Customer PKI, HSM custody and OCSP/CRL distribution are gated and not implemented.
"""

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

MAX_CSR_PEM_CHARS = 4096
MAX_VALIDITY_DAYS = 365
MIN_RSA_BITS = 3072
MAX_RSA_BITS = 4096
BACKDATE = timedelta(minutes=5)
PEM_CSR = re.compile(
    r"-----BEGIN CERTIFICATE REQUEST-----\n[A-Za-z0-9+/=\n]+\n-----END CERTIFICATE REQUEST-----\n?"
)
ALLOWED_HASHES = ("sha256", "sha384", "sha512")


class PkiError(ValueError):
    """A fixed, value-free reason code safe to return to an administrator."""


@dataclass(frozen=True)
class CsrInfo:
    key_algorithm: str


@dataclass(frozen=True)
class IssuedCertificate:
    pem: str
    fingerprint: str
    serial_hex: str
    not_before: datetime
    not_after: datetime
    key_algorithm: str


class IssuingCa:
    def __init__(self, chain_pem: bytes, key_pem: bytes) -> None:
        try:
            certificates = x509.load_pem_x509_certificates(chain_pem)
            key = serialization.load_pem_private_key(key_pem, password=None)
        except (ValueError, TypeError):
            raise PkiError("ca_invalid") from None
        if not 1 <= len(certificates) <= 4:
            raise PkiError("ca_invalid")
        if not isinstance(key, ec.EllipticCurvePrivateKey | rsa.RSAPrivateKey):
            raise PkiError("ca_invalid")
        self.certificate = certificates[0]
        self.chain_pem = chain_pem.decode("ascii")
        form = (serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        if key.public_key().public_bytes(*form) != self.certificate.public_key().public_bytes(
            *form
        ):
            raise PkiError("ca_invalid")
        try:
            constraints = self.certificate.extensions.get_extension_for_class(
                x509.BasicConstraints
            ).value
        except x509.ExtensionNotFound:
            raise PkiError("ca_invalid") from None
        if not constraints.ca:
            raise PkiError("ca_invalid")
        self._key = key
        self.public_key = key.public_key()

    def __repr__(self) -> str:
        return "IssuingCa(<redacted>)"

    def sign(self, builder: x509.CertificateBuilder) -> x509.Certificate:
        return builder.sign(self._key, hashes.SHA256())


def fingerprint_of(certificate: x509.Certificate) -> str:
    return hashlib.sha256(certificate.public_bytes(serialization.Encoding.DER)).hexdigest()


def parse_csr(pem: str) -> tuple[x509.CertificateSigningRequest, CsrInfo]:
    text = pem.replace("\r\n", "\n")
    if len(text) > MAX_CSR_PEM_CHARS or not PEM_CSR.fullmatch(text):
        raise PkiError("csr_malformed")
    try:
        csr = x509.load_pem_x509_csr(text.encode("ascii"))
        key = csr.public_key()
        signature_valid = csr.is_signature_valid
    except (ValueError, TypeError):
        raise PkiError("csr_malformed") from None
    if not signature_valid:
        raise PkiError("csr_signature_invalid")
    digest = csr.signature_hash_algorithm
    if digest is None or digest.name not in ALLOWED_HASHES:
        raise PkiError("csr_weak_signature")
    if isinstance(key, ec.EllipticCurvePublicKey):
        if key.curve.name not in {"secp256r1", "secp384r1"}:
            raise PkiError("csr_key_not_allowed")
        return csr, CsrInfo("ec-p256" if key.curve.name == "secp256r1" else "ec-p384")
    if isinstance(key, rsa.RSAPublicKey):
        if not MIN_RSA_BITS <= key.key_size <= MAX_RSA_BITS:
            raise PkiError("csr_key_not_allowed")
        return csr, CsrInfo(f"rsa-{key.key_size}")
    raise PkiError("csr_key_not_allowed")


def issue_certificate(
    ca: IssuingCa,
    csr: x509.CertificateSigningRequest,
    info: CsrInfo,
    label: str,
    now: datetime,
    validity_days: int,
) -> IssuedCertificate:
    if not 1 <= validity_days <= MAX_VALIDITY_DAYS:
        raise PkiError("validity_invalid")
    not_before = now.astimezone(UTC) - BACKDATE
    not_after = min(not_before + timedelta(days=validity_days), ca.certificate.not_valid_after_utc)
    if not_after <= now:
        raise PkiError("ca_expired")
    serial = secrets.randbits(159) + 1
    public_key = csr.public_key()
    builder = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, label[:60])]))
        .issuer_name(ca.certificate.subject)
        .public_key(public_key)
        .serial_number(serial)
        .not_valid_before(not_before)
        .not_valid_after(not_after)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(public_key), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca.public_key), critical=False
        )
    )
    certificate = ca.sign(builder)
    return IssuedCertificate(
        pem=certificate.public_bytes(serialization.Encoding.PEM).decode("ascii"),
        fingerprint=fingerprint_of(certificate),
        serial_hex=format(serial, "x"),
        not_before=not_before,
        not_after=not_after,
        key_algorithm=info.key_algorithm,
    )
