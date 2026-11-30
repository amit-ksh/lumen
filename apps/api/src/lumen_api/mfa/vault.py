"""Authenticated encryption for TOTP secrets (ADR-0052, ADR-0053).

`v2.` is AES-256-GCM through `cryptography` with a key from HKDF-SHA256 over the F8-resolved
MFA key (ADR-0054); the tenant and user ids are the associated data. `v1.` is the original
standard-library encrypt-then-MAC seal from F6: it is still readable, never written, and
`needs_reseal` tells a caller to rewrite it as `v2.` after a successful use.
"""

import base64
import hmac
import secrets
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

NONCE_BYTES = 16
GCM_NONCE_BYTES = 12
GCM_TAG_BYTES = 16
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
        self._gcm = AESGCM(
            HKDF(
                algorithm=hashes.SHA256(),
                length=32,
                salt=None,
                info=b"mediguard-mfa-aes256gcm-v2",
            ).derive(material)
        )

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

    @staticmethod
    def _aad(tenant_id: UUID, user_id: UUID) -> bytes:
        return b"mediguard-mfa-v2" + tenant_id.bytes + user_id.bytes

    @staticmethod
    def needs_reseal(sealed: str) -> bool:
        return not sealed.startswith("v2.")

    def seal(self, plaintext: bytes, tenant_id: UUID, user_id: UUID) -> str:
        if not 1 <= len(plaintext) <= MAX_PLAINTEXT:
            raise ValueError("MFA plaintext bounds")
        nonce = secrets.token_bytes(GCM_NONCE_BYTES)
        box = self._gcm.encrypt(nonce, plaintext, self._aad(tenant_id, user_id))
        return "v2." + base64.urlsafe_b64encode(nonce + box).decode("ascii")

    def open(self, sealed: str, tenant_id: UUID, user_id: UUID) -> bytes:
        if len(sealed) > 4096 or not sealed.startswith(("v1.", "v2.")):
            raise VaultError("Sealed value is malformed")
        try:
            raw = base64.urlsafe_b64decode(sealed[3:])
        except ValueError:
            raise VaultError("Sealed value is malformed") from None
        if sealed.startswith("v2."):
            if len(raw) < GCM_NONCE_BYTES + 1 + GCM_TAG_BYTES:
                raise VaultError("Sealed value is malformed")
            try:
                return self._gcm.decrypt(
                    raw[:GCM_NONCE_BYTES], raw[GCM_NONCE_BYTES:], self._aad(tenant_id, user_id)
                )
            except InvalidTag:
                raise VaultError("Sealed value failed authentication") from None
        return self._open_v1(raw, tenant_id, user_id)

    def _open_v1(self, raw: bytes, tenant_id: UUID, user_id: UUID) -> bytes:
        if len(raw) < NONCE_BYTES + 1 + TAG_BYTES:
            raise VaultError("Sealed value is malformed")
        nonce, rest = raw[:NONCE_BYTES], raw[NONCE_BYTES:]
        ciphertext, tag = rest[:-TAG_BYTES], rest[-TAG_BYTES:]
        if not hmac.compare_digest(tag, self._tag(tenant_id, user_id, nonce, ciphertext)):
            raise VaultError("Sealed value failed authentication")
        stream = self._stream(nonce, len(ciphertext))
        return bytes(a ^ b for a, b in zip(ciphertext, stream, strict=True))

    def seal_v1_for_tests(self, plaintext: bytes, tenant_id: UUID, user_id: UUID) -> str:
        """The retired F6 format, kept only so migration tests can build old rows."""
        nonce = secrets.token_bytes(NONCE_BYTES)
        stream = self._stream(nonce, len(plaintext))
        ciphertext = bytes(a ^ b for a, b in zip(plaintext, stream, strict=True))
        tag = self._tag(tenant_id, user_id, nonce, ciphertext)
        return "v1." + base64.urlsafe_b64encode(nonce + ciphertext + tag).decode("ascii")
