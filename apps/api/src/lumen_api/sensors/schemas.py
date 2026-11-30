from datetime import datetime
from typing import Literal
from uuid import UUID

from lumen_contracts.machine import (
    HeartbeatAck as HeartbeatAck,
)
from lumen_contracts.machine import (
    HeartbeatDiagnostics as HeartbeatDiagnostics,
)
from lumen_contracts.machine import (
    HeartbeatRequest as HeartbeatRequest,
)
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_serializer

from lumen_api.auth.schemas import RequestContract
from lumen_api.inventory.schemas import Name, Rationale, Version
from lumen_api.sensors.models import CaptureMode


class SensorCreate(RequestContract):
    slug: str = Field(min_length=2, max_length=63, pattern=r"^[a-z][a-z0-9-]*$")
    name: Name
    capture_segment_id: UUID
    capture_mode: CaptureMode = CaptureMode.FIXTURE
    sensor_interface: Name | None = None


class SensorPatch(RequestContract):
    version: Version
    name: Name


class CredentialChange(RequestContract):
    version: Version
    rationale: Rationale


class ContactHealth(BaseModel):
    state: Literal["unknown", "recent", "stale"]
    reason: Literal[
        "awaiting_first_heartbeat",
        "never_seen_overdue",
        "recent_contact",
        "heartbeat_overdue",
        "server_clock_uncertain",
    ]
    heartbeat_age_seconds: float | None


class SensorView(BaseModel):
    id: UUID
    tenant_id: UUID
    slug: str
    name: str
    capture_segment_id: UUID
    capture_scope: str
    capture_mode: CaptureMode
    sensor_interface: str | None
    version: int
    created_at: datetime
    last_seen_at: datetime | None
    heartbeat_sequence: int
    credential_status: Literal["active", "revoked", "key_unavailable", "rotation_required"]
    health: ContactHealth
    reported_diagnostics: HeartbeatDiagnostics | None
    # Provenance of the latest registered source session; null when none exists.
    source_provenance: (
        Literal["hand_authored_synthetic", "reviewed_synthetic_pcap", "qnx_lab_tap"] | None
    ) = None
    coverage_note: str = "Heartbeat contact only; capture coverage is unverified."


class SensorPage(BaseModel):
    items: list[SensorView]
    next_cursor: UUID | None


class IssuedCredentialView(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)
    sensor: SensorView
    token: SecretStr = Field(repr=False, json_schema_extra={"writeOnly": False})

    @field_serializer("token", when_used="json")
    def reveal_once(self, value: SecretStr) -> str:
        return value.get_secret_value()
