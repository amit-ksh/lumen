"""Opaque server-created session proofs, not client claims or bearer JWTs."""

import base64
import hmac
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from mediguard_api.secretstore.keyring import KeyRing


@dataclass(frozen=True)
class SessionLocator:
    tenant_id: UUID
    session_id: UUID


class SessionProofs:
    """Issues under the current secret; during a grace period sessions issued under the
    previous secret still verify (ADR-0054). Derived values that are not stored
    (cursors, intents, evidence aliases) use the current secret only."""

    def __init__(
        self,
        secret: str,
        previous: str | None = None,
        previous_until: datetime | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._ring = KeyRing(secret, previous, previous_until, clock=clock, label="Session key")

    @property
    def _key(self) -> bytes:
        return self._ring.current

    @staticmethod
    def _digest(key: bytes, domain: bytes, content: bytes) -> bytes:
        return hmac.digest(key, domain + b"\0" + content, "sha256")

    def _mac(self, domain: bytes, content: bytes) -> bytes:
        return self._digest(self._key, domain, content)

    def issue(self, tenant_id: UUID, session_id: UUID) -> str:
        data = tenant_id.bytes + session_id.bytes + secrets.token_bytes(32)
        return "v1." + base64.urlsafe_b64encode(data + self._mac(b"session", data)).decode("ascii")

    def locate(self, token: str) -> SessionLocator | None:
        if not re.fullmatch(r"v1\.[A-Za-z0-9_-]{128}", token):
            return None
        raw = base64.urlsafe_b64decode(token[3:])
        data, signature = raw[:64], raw[64:]
        if not any(
            hmac.compare_digest(signature, self._digest(key, b"session", data))
            for key in self._ring.keys()
        ):
            return None
        return SessionLocator(UUID(bytes=data[:16]), UUID(bytes=data[16:32]))

    def stored_hash(self, token: str) -> str:
        return self._mac(b"session-storage", token.encode("ascii")).hex()

    def stored_hash_candidates(self, token: str) -> tuple[str, ...]:
        return tuple(
            self._digest(key, b"session-storage", token.encode("ascii")).hex()
            for key in self._ring.keys()
        )

    def matches_stored(self, token: str, stored: str) -> bool:
        return any(
            hmac.compare_digest(stored, candidate)
            for candidate in self.stored_hash_candidates(token)
        )

    @staticmethod
    def _csrf(key: bytes, token: str) -> str:
        digest = SessionProofs._digest(key, b"csrf", token.encode("ascii"))
        return "v1." + base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")

    def csrf(self, token: str) -> str:
        return self._csrf(self._key, token)

    def check_csrf(self, token: str, supplied: str | None) -> bool:
        return bool(
            supplied
            and re.fullmatch(r"v1\.[A-Za-z0-9_-]{43}", supplied)
            and any(
                hmac.compare_digest(self._csrf(key, token), supplied) for key in self._ring.keys()
            )
        )

    def challenge_hash(self, token: str) -> str:
        return self._mac(b"login-challenge-storage", token.encode("ascii")).hex()

    def challenge_hash_candidates(self, token: str) -> tuple[str, ...]:
        return tuple(
            self._digest(key, b"login-challenge-storage", token.encode("ascii")).hex()
            for key in self._ring.keys()
        )

    def recovery_code_hash(self, normalized: str) -> str:
        return self._mac(b"mfa-recovery-code", normalized.encode("ascii")).hex()

    def recovery_code_hash_candidates(self, normalized: str) -> tuple[str, ...]:
        return tuple(
            self._digest(key, b"mfa-recovery-code", normalized.encode("ascii")).hex()
            for key in self._ring.keys()
        )

    def pkce_verifier(self, state: str) -> str:
        """Derived, so no verifier is ever stored; valid for the life of the state token."""
        digest = self._mac(b"oidc-pkce-verifier", state.encode("ascii"))
        return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")

    def binding_hash(self, value: str) -> str:
        return self._mac(b"oidc-binding", value.encode("ascii")).hex()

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
