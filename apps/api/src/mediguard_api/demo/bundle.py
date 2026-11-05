import hashlib
import json
import secrets
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4, uuid5

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from mediguard_api.auth.models import Role
from mediguard_api.sensors.proofs import SensorLocator, SensorProofs

NAMESPACE = UUID("3d687ba0-e87a-51c3-962e-8eaa3d1f4b9b")
SEED_VERSION = "lab-v1"
SYNTHETIC_EPOCH = datetime(2026, 11, 4, tzinfo=UTC)
TENANT_SLUG = "synthetic-lab"


def resource_id(name: str) -> UUID:
    return uuid5(NAMESPACE, name)


TENANT_ID = resource_id("tenant")
SEGMENT_ID = resource_id("segment")
SENSOR_ID = resource_id("sensor")
CREDENTIAL_ID = resource_id("sensor-initial-credential")
Password = Annotated[SecretStr, Field(min_length=12, max_length=512)]


class SeedBundle(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    schema_version: Literal[1] = 1
    bundle_id: UUID
    database_key: str = Field(pattern=r"^[a-f0-9]{64}$")
    passwords: dict[Role, Password]
    sensor_token: SecretStr = Field(min_length=155, max_length=155)

    @field_validator("schema_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("Unsupported seed bundle")
        return value

    @field_validator("passwords")
    @classmethod
    def exact_roles(cls, value: dict[Role, SecretStr]) -> dict[Role, SecretStr]:
        if set(value) != set(Role):
            raise ValueError("Incomplete seed bundle")
        return value

    def delivery_bytes(self) -> bytes:
        """Only the exclusive private-file sink calls this; normal repr/dumps stay redacted."""
        data = {
            "schema_version": 1,
            "bundle_id": str(self.bundle_id),
            "database_key": self.database_key,
            "passwords": {
                role.value: value.get_secret_value() for role, value in self.passwords.items()
            },
            "sensor_token": self.sensor_token.get_secret_value(),
        }
        return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
            "utf-8"
        )

    def digest(self) -> str:
        return hashlib.sha256(self.delivery_bytes()).hexdigest()

    def verify(self, proofs: SensorProofs, database_key: str) -> None:
        if self.database_key != database_key or proofs.locate(
            self.sensor_token.get_secret_value()
        ) != SensorLocator(TENANT_ID, SENSOR_ID, CREDENTIAL_ID):
            raise ValueError("Seed bundle does not match target or key")


def generate_bundle(proofs: SensorProofs, database_key: str) -> SeedBundle:
    return SeedBundle(
        bundle_id=uuid4(),
        database_key=database_key,
        passwords={role: SecretStr(secrets.token_urlsafe(32)) for role in Role},
        sensor_token=SecretStr(proofs.issue(TENANT_ID, SENSOR_ID, CREDENTIAL_ID)),
    )


def decode_bundle(content: bytes) -> SeedBundle:
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Invalid seed bundle")
            result[key] = value
        return result

    def finite(value: str) -> None:
        raise ValueError("Invalid seed bundle")

    return SeedBundle.model_validate(
        json.loads(content, object_pairs_hook=unique, parse_constant=finite)
    )
