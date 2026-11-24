"""Verified client-certificate fingerprint from the pinned loopback TLS proxy (ADR-0053).

The proxy terminates TLS, verifies the client certificate against the lab CA chain and forwards
the certificate's SHA-256 fingerprint with an HMAC over fingerprint, time, method and path.
The API trusts those headers only when the direct peer is the configured loopback address and
the HMAC verifies; otherwise they are ignored, as if absent. A forged header from any other
peer, or one with a bad signature, therefore never produces a certificate identity.
"""

import hashlib
import hmac
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from fastapi import Request

from mediguard_api.sensors.pki import IssuingCa

FINGERPRINT_HEADER: Final = "x-mediguard-client-fingerprint"
TIMESTAMP_HEADER: Final = "x-mediguard-client-timestamp"
SIGNATURE_HEADER: Final = "x-mediguard-client-signature"
MAX_SKEW_SECONDS: Final = 30
FINGERPRINT: Final = re.compile(r"[a-f0-9]{64}")
SIGNATURE: Final = re.compile(r"[a-f0-9]{64}")
LOOPBACK_PEERS: Final = frozenset({"127.0.0.1", "::1"})


def sign_client_headers(
    key: bytes, fingerprint: str, timestamp: int, method: str, path: str
) -> str:
    message = f"{fingerprint}\n{timestamp}\n{method.upper()}\n{path}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class SensorMtls:
    mode: str = "off"
    proxy_key: bytes | None = None
    proxy_peer: str = "127.0.0.1"
    ca: IssuingCa | None = None

    def __repr__(self) -> str:
        return f"SensorMtls(mode={self.mode!r})"

    def verified_fingerprint(self, request: Request, now: datetime) -> str | None:
        """The proxy-verified fingerprint, or None when absent, untrusted or unsigned."""
        if self.proxy_key is None or self.proxy_peer not in LOOPBACK_PEERS:
            return None
        peer = request.client.host if request.client else ""
        if peer != self.proxy_peer:
            return None
        fingerprint = request.headers.get(FINGERPRINT_HEADER, "")
        stamp = request.headers.get(TIMESTAMP_HEADER, "")
        signature = request.headers.get(SIGNATURE_HEADER, "")
        if (
            not FINGERPRINT.fullmatch(fingerprint)
            or not SIGNATURE.fullmatch(signature)
            or not stamp.isascii()
            or not stamp.isdecimal()
            or len(stamp) > 12
        ):
            return None
        if abs(now.timestamp() - int(stamp)) > MAX_SKEW_SECONDS:
            return None
        expected = sign_client_headers(
            self.proxy_key, fingerprint, int(stamp), request.method, request.url.path
        )
        return fingerprint if hmac.compare_digest(expected, signature) else None
