"""Opaque server-created session proofs, not client claims or bearer JWTs."""

import base64
import hmac
import re
import secrets
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class SessionLocator:
    tenant_id: UUID
    session_id: UUID


class SessionProofs:
    def __init__(self, secret: str) -> None:
        if len(secret.encode("utf-8")) < 32:
            raise ValueError("Session key is missing or too short")
        self._key = secret.encode("utf-8")

    def _mac(self, domain: bytes, content: bytes) -> bytes:
        return hmac.digest(self._key, domain + b"\0" + content, "sha256")

    def issue(self, tenant_id: UUID, session_id: UUID) -> str:
        data = tenant_id.bytes + session_id.bytes + secrets.token_bytes(32)
        return "v1." + base64.urlsafe_b64encode(data + self._mac(b"session", data)).decode("ascii")

    def locate(self, token: str) -> SessionLocator | None:
        if not re.fullmatch(r"v1\.[A-Za-z0-9_-]{128}", token):
            return None
        raw = base64.urlsafe_b64decode(token[3:])
        data, signature = raw[:64], raw[64:]
        if not hmac.compare_digest(signature, self._mac(b"session", data)):
            return None
        return SessionLocator(UUID(bytes=data[:16]), UUID(bytes=data[16:32]))

    def stored_hash(self, token: str) -> str:
        return self._mac(b"session-storage", token.encode("ascii")).hex()

    def csrf(self, token: str) -> str:
        return "v1." + base64.urlsafe_b64encode(self._mac(b"csrf", token.encode("ascii"))).decode(
            "ascii"
        ).rstrip("=")

    def check_csrf(self, token: str, supplied: str | None) -> bool:
        return bool(
            supplied
            and re.fullmatch(r"v1\.[A-Za-z0-9_-]{43}", supplied)
            and hmac.compare_digest(self.csrf(token), supplied)
        )

    def budget_key(self, label: str) -> str:
        return self._mac(b"auth-rate", label.encode("utf-8")).hex()

    def cursor_signature(self, content: bytes) -> str:
        if len(content) > 1024:
            raise ValueError("cursor_bounds")
        return self._mac(b"resource-cursor", content).hex()

    def investigation_intent(self, content: bytes) -> str:
        if len(content) > 65_536:
            raise ValueError("intent_bounds")
        return self._mac(b"investigation-intent-v1", content).hex()

    def evidence_reference(self, content: bytes) -> str:
        if type(content) is not bytes or not 1 <= len(content) <= 1024:
            raise ValueError("evidence_reference_bounds")
        return self._mac(b"ai-evidence-ref-v1", content).hex()
