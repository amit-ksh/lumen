from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from mediguard_contracts.fixture_catalog import ApprovedFixture
from mediguard_contracts.network import MAX_BATCH_RECORDS, MAX_LINE_BYTES, Fingerprint, RecordKey


class RequestContract(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class IngestRow(RequestContract):
    stable_record_key: RecordKey
    zeek_json: str = Field(strict=True, min_length=1, max_length=MAX_LINE_BYTES)


class IngestRequest(RequestContract):
    schema_version: Literal[1] = 1
    source_session_id: UUID
    batch_id: UUID
    records: tuple[IngestRow, ...] = Field(min_length=1, max_length=MAX_BATCH_RECORDS)

    @field_validator("schema_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Schema version must be an integer")
        return value


class RowOutcome(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)
    index: int = Field(ge=0, le=499)
    outcome: Literal["accepted", "duplicate", "rejected"]
    code: Literal[
        "ok",
        "invalid_connection",
        "line_too_large",
        "duplicate_json_key",
        "nonfinite_number",
        "expected_object",
        "unreviewed_record",
        "record_conflict",
        "source_completed",
    ]
    event_id: UUID | None


class BatchReceipt(BaseModel):
    schema_version: Literal[1] = 1
    batch_id: UUID
    source_session_id: UUID
    received_at: datetime
    input_count: int = Field(ge=1, le=500)
    accepted_count: int = Field(ge=0, le=500)
    duplicate_count: int = Field(ge=0, le=500)
    rejected_count: int = Field(ge=0, le=500)
    results: tuple[RowOutcome, ...] = Field(min_length=1, max_length=500)


class SourceRegister(RequestContract):
    schema_version: Literal[1] = 1
    mode: Literal["fixture"]
    fixture_id: RecordKey
    manifest_sha256: Fingerprint
    content_sha256: Fingerprint
    simulation_run_id: UUID | None = None

    @field_validator("schema_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Schema version must be an integer")
        return value


class SourceView(ApprovedFixture):
    model_config = ConfigDict(from_attributes=True, frozen=True, extra="forbid")
    id: UUID
    tenant_id: UUID
    sensor_id: UUID
    capture_segment_id: UUID
    created_credential_id: UUID
    simulation_run_id: UUID | None
    created_at: datetime


class RegistrationResult(BaseModel):
    outcome: Literal["registered", "existing"]
    source: SourceView


class SourceCatalog(BaseModel):
    inputs: tuple[ApprovedFixture, ...] = Field(max_length=32)


class SourceComplete(RequestContract):
    schema_version: Literal[1] = 1
    completion_key: UUID

    @field_validator("schema_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Schema version must be an integer")
        return value


class CompletionView(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True, extra="forbid")
    schema_version: Literal[1]
    digest_version: Literal[1]
    id: UUID
    source_session_id: UUID
    completion_key: UUID
    completed_credential_id: UUID
    accepted_count: int = Field(ge=1, le=10000)
    facts_sha256: Fingerprint
    clock_basis: Literal["registered_fixture"]
    synthetic_start_at: datetime
    watermark_at: datetime
    completed_at: datetime


class ReportedCaptureState(StrEnum):
    UNKNOWN = "unknown"
    RUNNING = "running"
    STOPPED = "stopped"
    NOT_APPLICABLE = "not_applicable"


ComponentVersion = Annotated[
    str, Field(min_length=1, max_length=32, pattern=r"^[0-9][0-9A-Za-z.+-]*$")
]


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
