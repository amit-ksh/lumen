from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_serializer, field_validator

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.inventory.schemas import Name, Rationale, Version
from mediguard_api.sensors.models import CaptureMode, ReportedCaptureState

ComponentVersion = Annotated[
    str, Field(min_length=1, max_length=32, pattern=r"^[0-9][0-9A-Za-z.+-]*$")
]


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


class HeartbeatDiagnostics(RequestContract):
    forwarder_version: ComponentVersion | None = None
    zeek_version: ComponentVersion | None = None
    reported_capture_state: ReportedCaptureState = ReportedCaptureState.UNKNOWN
    capture_drops: int | None = Field(default=None, strict=True, ge=0, le=2**63 - 1)
    pending_records: int | None = Field(default=None, strict=True, ge=0, le=1_000_000)


class HeartbeatRequest(HeartbeatDiagnostics):
    schema_version: Literal[1] = 1
    heartbeat_id: UUID

    @field_validator("schema_version", mode="before")
    @classmethod
    def strict_schema_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("Unsupported heartbeat schema version")
        return value


class HeartbeatAck(BaseModel):
    sensor_id: UUID
    heartbeat_id: UUID
    received_at: datetime
    outcome: Literal["accepted", "duplicate"]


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
