import base64
import hmac
import re
import secrets
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class SensorLocator:
    tenant_id: UUID
    sensor_id: UUID
    credential_id: UUID


class SensorProofs:
    def __init__(self, pepper: str) -> None:
        if len(pepper.encode("utf-8")) < 32:
            raise ValueError("Sensor key is missing or too short")
        self._key = pepper.encode("utf-8")

    def _mac(self, domain: bytes, data: bytes) -> bytes:
        return hmac.digest(self._key, domain + b"\0" + data, "sha256")

    @property
    def key_id(self) -> str:
        return self._mac(b"sensor-key-id", b"").hex()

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
        if not hmac.compare_digest(signature, self._mac(b"sensor-v1", data)):
            return None
        return SensorLocator(
            UUID(bytes=data[:16]), UUID(bytes=data[16:32]), UUID(bytes=data[32:48])
        )

    def stored_hash(self, token: str) -> str:
        return self._mac(b"sensor-storage", token.encode("ascii")).hex()

    def budget_key(self, label: str) -> str:
        return self._mac(b"sensor-rate", label.encode("utf-8")).hex()
