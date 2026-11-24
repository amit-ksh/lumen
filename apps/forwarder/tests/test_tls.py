"""Forwarder client-certificate configuration (F7; ADR-0053). Synthetic lab keys, loopback only."""

import os
import ssl
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from mediguard_api.sensors import pki
from mediguard_forwarder.errors import ForwarderError
from mediguard_forwarder.tls import tls_client, tls_files

from scripts.lab_ca import create


class Hello(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        body = b"ok"
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        return


@pytest.fixture
def material(tmp_path):
    lab = tmp_path / "lab"
    create(lab, datetime.now(UTC))
    ca = pki.IssuingCa(
        (lab / "issuing-chain.pem").read_bytes(), (lab / "issuing-ca.key").read_bytes()
    )
    key = ec.generate_private_key(ec.SECP256R1())
    request = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "x")]))
        .sign(key, hashes.SHA256())
    )
    csr, info = pki.parse_csr(request.public_bytes(serialization.Encoding.PEM).decode())
    issued = pki.issue_certificate(ca, csr, info, "fixture-sensor-a", datetime.now(UTC), 5)
    chain = tmp_path / "client.pem"
    chain.write_text(issued.pem + ca.chain_pem)
    client_key = tmp_path / "client.key"
    client_key.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    os.chmod(client_key, 0o600)
    return lab, chain, client_key


def test_files_are_all_or_none_and_must_be_regular_private_files(material, tmp_path) -> None:
    lab, chain, key = material
    assert tls_files(None, None, None) is None
    for partial in ((str(lab / "ca-bundle.pem"), None, None), (None, str(chain), str(key))):
        with pytest.raises(ForwarderError, match="invalid_tls_files"):
            tls_files(*partial)
    with pytest.raises(ForwarderError, match="invalid_tls_files"):
        tls_files(str(lab / "ca-bundle.pem"), str(chain), str(tmp_path / "missing.key"))
    with pytest.raises(ForwarderError, match="invalid_tls_files"):
        tls_files(str(lab / "ca-bundle.pem"), str(chain), str(tmp_path))
    empty = tmp_path / "empty.key"
    empty.write_bytes(b"")
    with pytest.raises(ForwarderError, match="invalid_tls_files"):
        tls_files(str(lab / "ca-bundle.pem"), str(chain), str(empty))
    files = tls_files(str(lab / "ca-bundle.pem"), str(chain), str(key))
    assert files is not None and str(key) not in repr(files)


def test_client_presents_its_certificate_to_a_server_that_requires_one(material) -> None:
    lab, chain, key = material
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(lab / "proxy-server.pem", lab / "proxy-server.key")
    context.load_verify_locations(cafile=str(lab / "ca-bundle.pem"))
    context.verify_mode = ssl.CERT_REQUIRED
    server = HTTPServer(("127.0.0.1", 0), Hello)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        files = tls_files(str(lab / "ca-bundle.pem"), str(chain), str(key))
        assert files is not None
        with tls_client(files) as client:
            assert client.get(f"https://127.0.0.1:{server.server_port}/").text == "ok"
        # A client without a certificate is refused by the same server.
        import httpx

        bare = httpx.Client(verify=ssl.create_default_context(cafile=str(lab / "ca-bundle.pem")))
        with pytest.raises(httpx.HTTPError), bare:
            bare.get(f"https://127.0.0.1:{server.server_port}/")
    finally:
        server.shutdown()
