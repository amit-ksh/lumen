"""Create the local lab PKI for sensor mTLS (F7; ADR-0053): a root CA, an issuing CA and a
loopback proxy server certificate. Keys stay in the git-ignored `data/lab-pki`.

Lab only. Nothing here is customer PKI, HSM custody or revocation distribution. Existing files
are never overwritten; delete the directory yourself to start again. Output lists paths only.
"""

import argparse
import ipaddress
import os
import secrets
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "data" / "lab-pki"


def write_private(path: Path, data: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)


def name(common_name: str) -> x509.Name:
    return x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "MediGuard Lab (synthetic)"),
            x509.NameAttribute(NameOID.COMMON_NAME, common_name),
        ]
    )


def builder(
    subject: x509.Name,
    issuer: x509.Name,
    key: ec.EllipticCurvePrivateKey,
    signer: ec.EllipticCurvePrivateKey,
    now: datetime,
    days: int,
) -> x509.CertificateBuilder:
    return (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(secrets.randbits(159) + 1)
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=days))
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), critical=False
        )
    )


def ca_certificate(
    subject: x509.Name,
    issuer: x509.Name,
    key: ec.EllipticCurvePrivateKey,
    signer: ec.EllipticCurvePrivateKey,
    now: datetime,
    days: int,
    path_length: int,
) -> x509.Certificate:
    return (
        builder(subject, issuer, key, signer, now, days)
        .add_extension(x509.BasicConstraints(ca=True, path_length=path_length), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .sign(signer, hashes.SHA384())
    )


def pem_key(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def pem_cert(*certificates: x509.Certificate) -> bytes:
    return b"".join(item.public_bytes(serialization.Encoding.PEM) for item in certificates)


def create(directory: Path, now: datetime) -> list[Path]:
    root_dir = directory
    marker = root_dir / "ca-bundle.pem"
    if marker.exists():
        raise SystemExit("lab-pki already exists; refusing to overwrite (delete it to recreate)")
    root_dir.mkdir(parents=True, exist_ok=True)

    root_key = ec.generate_private_key(ec.SECP384R1())
    root_name = name("MediGuard Lab Root CA")
    root_cert = ca_certificate(root_name, root_name, root_key, root_key, now, 3650, 1)

    issuing_key = ec.generate_private_key(ec.SECP384R1())
    issuing_name = name("MediGuard Lab Sensor Issuing CA")
    issuing_cert = ca_certificate(issuing_name, root_name, issuing_key, root_key, now, 1825, 0)

    proxy_key = ec.generate_private_key(ec.SECP256R1())
    proxy_cert = (
        builder(name("mediguard-lab-mtls-proxy"), issuing_name, proxy_key, issuing_key, now, 365)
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
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName("localhost"),
                    x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                    x509.IPAddress(ipaddress.ip_address("::1")),
                ]
            ),
            critical=False,
        )
        .sign(issuing_key, hashes.SHA256())
    )

    written = {
        "root-ca.pem": pem_cert(root_cert),
        "root-ca.key": pem_key(root_key),
        "issuing-ca.pem": pem_cert(issuing_cert),
        "issuing-ca.key": pem_key(issuing_key),
        # The API reads this chain (issuing certificate first) with SENSOR_CA_CHAIN_FILE.
        "issuing-chain.pem": pem_cert(issuing_cert, root_cert),
        "proxy-server.pem": pem_cert(proxy_cert, issuing_cert),
        "proxy-server.key": pem_key(proxy_key),
        # The proxy verifies client certificates against this bundle; clients trust it too.
        "ca-bundle.pem": pem_cert(root_cert, issuing_cert),
        "proxy-hmac.key": secrets.token_urlsafe(48).encode("ascii"),
    }
    paths = []
    for file_name, data in written.items():
        path = root_dir / file_name
        write_private(path, data)
        paths.append(path)
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the local lab PKI (synthetic, loopback).")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    args = parser.parse_args()
    for path in create(args.dir.resolve(), datetime.now(UTC)):
        print(path)
    print("keys are private lab files; never commit them")
    return 0


if __name__ == "__main__":
    sys.exit(main())
