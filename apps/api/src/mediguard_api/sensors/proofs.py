import base64
import hmac
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from mediguard_api.secretstore.keyring import KeyRing


@dataclass(frozen=True)
class SensorLocator:
    tenant_id: UUID
    sensor_id: UUID
    credential_id: UUID


class SensorProofs:
    """Tokens are signed and stored under the current pepper; during a grace period a
    previous pepper still verifies tokens issued under it (ADR-0054)."""

    def __init__(
        self,
        pepper: str,
        previous: str | None = None,
        previous_until: datetime | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._ring = KeyRing(pepper, previous, previous_until, clock=clock, label="Sensor key")

    @property
    def _key(self) -> bytes:
        return self._ring.current

    @staticmethod
    def _digest(key: bytes, domain: bytes, data: bytes) -> bytes:
        return hmac.digest(key, domain + b"\0" + data, "sha256")

    def _mac(self, domain: bytes, data: bytes) -> bytes:
        return self._digest(self._key, domain, data)

    @staticmethod
    def _key_id(key: bytes) -> str:
        return SensorProofs._digest(key, b"sensor-key-id", b"").hex()

    @property
    def key_id(self) -> str:
        return self._key_id(self._key)

    def key_status(self, key_id: str | None) -> Literal["current", "previous", "retired"]:
        if key_id is not None:
            for index, key in enumerate(self._ring.keys()):
                if hmac.compare_digest(key_id, self._key_id(key)):
                    return "current" if index == 0 else "previous"
        return "retired"

    def verify_stored(self, token: str, key_id: str | None, stored: str | None) -> bool:
        """The stored hash must match under the key named by key_id, if still accepted."""
        if key_id is None or stored is None:
            return False
        for key in self._ring.keys():
            if hmac.compare_digest(key_id, self._key_id(key)):
                expected = self._digest(key, b"sensor-storage", token.encode("ascii")).hex()
                return hmac.compare_digest(stored, expected)
        return False

    def issue(self, tenant_id: UUID, sensor_id: UUID, credential_id: UUID) -> str:
        data = tenant_id.bytes + sensor_id.bytes + credential_id.bytes + secrets.token_bytes(32)
        return "mgs1." + base64.urlsafe_b64encode(data + self._mac(b"sensor-v1", data)).decode(
            "ascii"
        ).rstrip("=")

    def locate(self, token: str) -> SensorLocator | None:
        if not re.fullmatch(r"mgs1\.[A-Za-z0-9_-]{150}", token):
            return None
        raw = base64.urlsafe_b64decode(token[5:] + "==")
        data, signature = raw[:80], raw[80:]
        if not any(
            hmac.compare_digest(signature, self._digest(key, b"sensor-v1", data))
            for key in self._ring.keys()
        ):
            return None
        return SensorLocator(
            UUID(bytes=data[:16]), UUID(bytes=data[16:32]), UUID(bytes=data[32:48])
        )

    def stored_hash(self, token: str) -> str:
        return self._mac(b"sensor-storage", token.encode("ascii")).hex()

    def budget_key(self, label: str) -> str:
        return self._mac(b"sensor-rate", label.encode("utf-8")).hex()
