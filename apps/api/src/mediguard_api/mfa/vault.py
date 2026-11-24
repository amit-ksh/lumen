"""Authenticated encryption for TOTP secrets using only the standard library.

Encrypt-then-MAC: an HMAC-SHA256 counter keystream and an HMAC-SHA256 tag that binds the
ciphertext to its tenant and user. Keys derive from the F8-resolved MFA key (ADR-0054). A
vetted AEAD (AES-GCM through `cryptography`) is the planned replacement once F7 adds that
dependency; the `v1.` prefix versions the format.
"""

import base64
import hmac
import secrets
from uuid import UUID

NONCE_BYTES = 16
TAG_BYTES = 32
MAX_PLAINTEXT = 1024


class VaultError(ValueError):
    """Sealed data could not be authenticated; the message is safe to log."""


class MfaVault:
    def __init__(self, key: str) -> None:
        material = key.encode("utf-8")
        if len(material) < 32:
            raise ValueError("MFA key is missing or too short")
        self._enc = hmac.digest(material, b"mediguard-mfa-enc-v1", "sha256")
        self._mac = hmac.digest(material, b"mediguard-mfa-mac-v1", "sha256")

    def __repr__(self) -> str:
        return "MfaVault(<redacted>)"

    __str__ = __repr__

    def _stream(self, nonce: bytes, length: int) -> bytes:
        blocks = bytearray()
        counter = 0
        while len(blocks) < length:
            blocks += hmac.digest(self._enc, nonce + counter.to_bytes(4, "big"), "sha256")
            counter += 1
        return bytes(blocks[:length])

    def _tag(self, tenant_id: UUID, user_id: UUID, nonce: bytes, ciphertext: bytes) -> bytes:
        return hmac.digest(
            self._mac, tenant_id.bytes + user_id.bytes + nonce + ciphertext, "sha256"
        )

    def seal(self, plaintext: bytes, tenant_id: UUID, user_id: UUID) -> str:
        if not 1 <= len(plaintext) <= MAX_PLAINTEXT:
            raise ValueError("MFA plaintext bounds")
        nonce = secrets.token_bytes(NONCE_BYTES)
        stream = self._stream(nonce, len(plaintext))
        ciphertext = bytes(a ^ b for a, b in zip(plaintext, stream, strict=True))
        tag = self._tag(tenant_id, user_id, nonce, ciphertext)
        return "v1." + base64.urlsafe_b64encode(nonce + ciphertext + tag).decode("ascii")

    def open(self, sealed: str, tenant_id: UUID, user_id: UUID) -> bytes:
        if not sealed.startswith("v1.") or len(sealed) > 4096:
            raise VaultError("Sealed value is malformed")
        try:
            raw = base64.urlsafe_b64decode(sealed[3:])
        except ValueError:
            raise VaultError("Sealed value is malformed") from None
        if len(raw) < NONCE_BYTES + 1 + TAG_BYTES:
            raise VaultError("Sealed value is malformed")
        nonce, rest = raw[:NONCE_BYTES], raw[NONCE_BYTES:]
        ciphertext, tag = rest[:-TAG_BYTES], rest[-TAG_BYTES:]
        if not hmac.compare_digest(tag, self._tag(tenant_id, user_id, nonce, ciphertext)):
            raise VaultError("Sealed value failed authentication")
        stream = self._stream(nonce, len(ciphertext))
        return bytes(a ^ b for a, b in zip(ciphertext, stream, strict=True))
