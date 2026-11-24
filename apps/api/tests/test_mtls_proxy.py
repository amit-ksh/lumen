"""The pinned loopback TLS proxy against a stub upstream (F7; ADR-0053). Synthetic only."""

import http.client
import json
import ssl
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from mediguard_api.sensors import pki
from mediguard_api.sensors.mtls import SensorMtls

from scripts.lab_ca import create
from scripts.mtls_proxy import make_server


class Echo(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("content-length") or 0)
        self.rfile.read(length)
        body = json.dumps({k.lower(): v for k, v in self.headers.items()}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        return


def client_material(directory: Path, ca: pki.IssuingCa, name: str) -> tuple[Path, Path, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    request = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "x")]))
        .sign(key, hashes.SHA256())
    )
    csr, info = pki.parse_csr(request.public_bytes(serialization.Encoding.PEM).decode())
    issued = pki.issue_certificate(ca, csr, info, "fixture-sensor-a", datetime.now(UTC), 5)
    chain = directory / f"{name}.pem"
    chain.write_text(issued.pem + ca.certificate.public_bytes(serialization.Encoding.PEM).decode())
    key_path = directory / f"{name}.key"
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return chain, key_path, issued.fingerprint


@pytest.fixture
def lab(tmp_path):
    pki_dir = tmp_path / "lab"
    create(pki_dir, datetime.now(UTC))
    ca = pki.IssuingCa(
        (pki_dir / "issuing-chain.pem").read_bytes(), (pki_dir / "issuing-ca.key").read_bytes()
    )
    upstream = HTTPServer(("127.0.0.1", 0), Echo)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    key = (pki_dir / "proxy-hmac.key").read_bytes().strip()
    proxy = make_server(pki_dir, ("127.0.0.1", 0), ("127.0.0.1", upstream.server_port), key)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    yield SimpleNamespace(dir=pki_dir, ca=ca, port=proxy.server_address[1], key=key, tmp=tmp_path)
    proxy.shutdown()
    upstream.shutdown()


def call(lab, cert=None, headers=None, bundle=None) -> http.client.HTTPResponse:
    context = ssl.create_default_context(cafile=str(bundle or lab.dir / "ca-bundle.pem"))
    if cert:
        context.load_cert_chain(*cert)
    connection = http.client.HTTPSConnection("127.0.0.1", lab.port, context=context, timeout=10)
    connection.request("POST", "/api/v1/sensor/heartbeat?x=1", body=b"{}", headers=headers or {})
    return connection.getresponse()


def test_valid_client_certificate_is_forwarded_as_a_signed_fingerprint(lab) -> None:
    chain, key, fingerprint = client_material(lab.tmp, lab.ca, "good")
    # Client-supplied identity headers are dropped before the proxy's own are added.
    response = call(
        lab,
        (chain, key),
        {
            "x-mediguard-client-fingerprint": "ab" * 32,
            "x-mediguard-client-signature": "cd" * 32,
            "Authorization": "Bearer opaque",
        },
    )
    assert response.status == 200
    seen = json.loads(response.read())
    assert seen["x-mediguard-client-fingerprint"] == fingerprint
    assert seen["authorization"] == "Bearer opaque"
    # The API-side verifier accepts exactly what the proxy produced.
    request = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"),
        headers=seen,
        method="POST",
        url=SimpleNamespace(path="/api/v1/sensor/heartbeat"),
    )
    mtls = SensorMtls(mode="required", proxy_key=lab.key)
    assert mtls.verified_fingerprint(request, datetime.now(UTC)) == fingerprint


def test_missing_and_foreign_ca_client_certificates_never_reach_the_upstream(lab) -> None:
    foreign_dir = lab.tmp / "foreign"
    create(foreign_dir, datetime.now(UTC))
    foreign = pki.IssuingCa(
        (foreign_dir / "issuing-chain.pem").read_bytes(),
        (foreign_dir / "issuing-ca.key").read_bytes(),
    )
    chain, key, _ = client_material(lab.tmp, foreign, "foreign")
    for cert in (None, (chain, key)):
        with pytest.raises((ssl.SSLError, ConnectionError, OSError)):
            response = call(lab, cert)
            response.read()
            # TLS 1.3 may surface the refusal on first read instead of the handshake.
            raise AssertionError(f"served status {response.status}")


def test_the_proxy_refuses_a_non_loopback_listener_and_a_short_key(lab) -> None:
    with pytest.raises(SystemExit):
        make_server(lab.dir, ("0.0.0.0", 0), ("127.0.0.1", 9), lab.key)  # noqa: S104
    with pytest.raises(SystemExit):
        make_server(lab.dir, ("127.0.0.1", 0), ("10.0.0.5", 9), lab.key)
    with pytest.raises(SystemExit):
        make_server(lab.dir, ("127.0.0.1", 0), ("127.0.0.1", 9), b"short")
