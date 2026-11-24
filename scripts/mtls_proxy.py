"""Pinned loopback TLS-terminating proxy for the sensor mTLS lab (F7; ADR-0053).

Lab only. It listens on loopback, requires a client certificate chained to the lab CA bundle,
and forwards each request to one pinned loopback API address. The only identity it adds is the
verified certificate's SHA-256 fingerprint in three headers signed with an HMAC key shared with
the API; any client-supplied header of the same names is dropped first. It never reads, logs or
stores bodies beyond relaying them, and it takes no tenant or sensor identity from the
certificate subject. Customer PKI, HSM custody and OCSP/CRL checks are not implemented.
"""

import argparse
import hashlib
import hmac
import http.client
import ipaddress
import ssl
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

MAX_BODY = 1_048_576
UPSTREAM_TIMEOUT = 15
HEADER_PREFIX = "x-mediguard-client-"
HOP_BY_HOP = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "host",
        "content-length",
    }
)


def sign(key: bytes, fingerprint: str, timestamp: int, method: str, path: str) -> str:
    message = f"{fingerprint}\n{timestamp}\n{method.upper()}\n{path}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def loopback(address: str) -> bool:
    try:
        return ipaddress.ip_address(address).is_loopback
    except ValueError:
        return False


def server_context(pki: Path) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(pki / "proxy-server.pem", pki / "proxy-server.key")
    context.load_verify_locations(cafile=str(pki / "ca-bundle.pem"))
    context.verify_mode = ssl.CERT_REQUIRED
    return context


def make_handler(upstream: tuple[str, int], key: bytes) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"
        server_version = "mediguard-lab-mtls"
        sys_version = ""

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return  # no request lines, headers or bodies are logged

        def _relay(self) -> None:
            der = self.connection.getpeercert(binary_form=True)  # type: ignore[attr-defined]
            if not der:
                self.send_error(401)
                return
            try:
                length = int(self.headers.get("content-length") or 0)
            except ValueError:
                self.send_error(400)
                return
            if not 0 <= length <= MAX_BODY:
                self.send_error(413)
                return
            body = self.rfile.read(length) if length else None
            path = self.path
            signed_path = path.split("?", 1)[0]
            fingerprint = hashlib.sha256(der).hexdigest()
            stamp = int(time.time())
            headers = {
                name: value
                for name, value in self.headers.items()
                if name.lower() not in HOP_BY_HOP and not name.lower().startswith(HEADER_PREFIX)
            }
            headers[HEADER_PREFIX + "fingerprint"] = fingerprint
            headers[HEADER_PREFIX + "timestamp"] = str(stamp)
            headers[HEADER_PREFIX + "signature"] = sign(
                key, fingerprint, stamp, self.command, signed_path
            )
            connection = http.client.HTTPConnection(*upstream, timeout=UPSTREAM_TIMEOUT)
            try:
                connection.request(self.command, path, body=body, headers=headers)
                response = connection.getresponse()
                data = response.read(MAX_BODY + 1)
            except (OSError, http.client.HTTPException):
                self.send_error(502)
                return
            finally:
                connection.close()
            self.send_response(response.status)
            for name, value in response.getheaders():
                if name.lower() not in HOP_BY_HOP:
                    self.send_header(name, value)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _relay  # noqa: N815

    return Handler


def make_server(
    pki: Path, listen: tuple[str, int], upstream: tuple[str, int], key: bytes
) -> ThreadingHTTPServer:
    if not loopback(listen[0]) or not loopback(upstream[0]):
        raise SystemExit("the lab proxy listens and forwards on loopback only")
    if len(key) < 32:
        raise SystemExit("the proxy signing key is too short")
    server = ThreadingHTTPServer(listen, make_handler(upstream, key))
    server.daemon_threads = True
    server.socket = server_context(pki).wrap_socket(server.socket, server_side=True)
    return server


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Pinned loopback mTLS proxy (lab).")
    parser.add_argument("--pki", type=Path, default=root / "data" / "lab-pki")
    parser.add_argument("--listen-port", type=int, default=8443)
    parser.add_argument("--upstream-port", type=int, default=8000)
    args = parser.parse_args()
    key = (args.pki / "proxy-hmac.key").read_bytes().strip()
    server = make_server(
        args.pki, ("127.0.0.1", args.listen_port), ("127.0.0.1", args.upstream_port), key
    )
    print(f"mtls proxy listening on 127.0.0.1:{args.listen_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
