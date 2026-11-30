from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from lumen_contracts.fixture_catalog import ApprovedFixture
from lumen_contracts.network import MAX_BATCH_RECORDS, MAX_LINE_BYTES, Fingerprint, RecordKey
from lumen_contracts.pcap_catalog import CATALOG_ID, ApprovedPcap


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


class DnsIngestRequest(RequestContract):
    """Synthetic DNS rows (ADR-0047). No source session: tenant and sensor come from the token."""

    schema_version: Literal[1] = 1
    batch_id: UUID
    records: tuple[IngestRow, ...] = Field(min_length=1, max_length=MAX_BATCH_RECORDS)

    @field_validator("schema_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Schema version must be an integer")
        return value


class DnsRowOutcome(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True, extra="forbid")
    index: int = Field(ge=0, le=499)
    outcome: Literal["accepted", "duplicate", "rejected"]
    code: Literal[
        "ok",
        "invalid_dns_query",
        "line_too_large",
        "duplicate_json_key",
        "nonfinite_number",
        "expected_object",
        "record_conflict",
    ]
    observation_id: UUID | None


class DnsBatchReceipt(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True, extra="forbid")
    schema_version: Literal[1] = 1
    batch_id: UUID
    received_at: AwareDatetime
    input_count: int = Field(ge=1, le=500)
    accepted_count: int = Field(ge=0, le=500)
    duplicate_count: int = Field(ge=0, le=500)
    rejected_count: int = Field(ge=0, le=500)
    results: tuple[DnsRowOutcome, ...] = Field(min_length=1, max_length=500)


class IdentityIngestRequest(RequestContract):
    """Synthetic passive identity rows (ADR-0048). Tenant and sensor come from the token."""

    schema_version: Literal[1] = 1
    batch_id: UUID
    records: tuple[IngestRow, ...] = Field(min_length=1, max_length=MAX_BATCH_RECORDS)

    @field_validator("schema_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Schema version must be an integer")
        return value


class IdentityRowOutcome(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True, extra="forbid")
    index: int = Field(ge=0, le=499)
    outcome: Literal["accepted", "duplicate", "rejected"]
    code: Literal[
        "ok",
        "invalid_identity_observation",
        "line_too_large",
        "duplicate_json_key",
        "nonfinite_number",
        "expected_object",
        "record_conflict",
        "segment_mismatch",
    ]
    observation_id: UUID | None


class IdentityBatchReceipt(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True, extra="forbid")
    schema_version: Literal[1] = 1
    batch_id: UUID
    received_at: AwareDatetime
    input_count: int = Field(ge=1, le=500)
    accepted_count: int = Field(ge=0, le=500)
    duplicate_count: int = Field(ge=0, le=500)
    rejected_count: int = Field(ge=0, le=500)
    results: tuple[IdentityRowOutcome, ...] = Field(min_length=1, max_length=500)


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


class PcapSourceRegister(RequestContract):
    """Reviewed synthetic PCAP; digests come from the server catalog, never this body."""

    schema_version: Literal[1] = 1
    input_kind: Literal["reviewed_pcap"]
    catalog_id: str = Field(pattern=CATALOG_ID)
    simulation_run_id: UUID | None = None

    @field_validator("schema_version", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Schema version must be an integer")
        return value


class QnxLabTapSourceRegister(RequestContract):
    """Sanitized lab-tap import (ADR-0065 point 4). Sensor and tenant come from the credential.

    The server never receives the PCAP, so the digest, packet count and ``payload_bytes`` are
    sensor assertions taken from the importer manifest. ``payload_bytes`` must be exactly 0.
    """

    schema_version: Literal[1] = 1
    input_kind: Literal["qnx_lab_tap"]
    pcap_sha256: Fingerprint
    packet_count: int = Field(strict=True, ge=1, le=500_000)
    payload_bytes: Literal[0]
    import_manifest_sha256: Fingerprint
    connections_sha256: Fingerprint
    zeek_runtime_digest: Fingerprint
    record_count: int = Field(strict=True, ge=1, le=10_000)
    window_start_at: AwareDatetime
    window_end_at: AwareDatetime
    simulation_run_id: UUID | None = None

    @field_validator("schema_version", "payload_bytes", mode="before")
    @classmethod
    def exact_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Value must be an integer")
        return value

    @model_validator(mode="after")
    def ordered_window(self) -> "QnxLabTapSourceRegister":
        if self.window_end_at < self.window_start_at:
            raise ValueError("Window end precedes window start")
        return self


class SourceView(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True, extra="forbid")
    fixture_id: RecordKey
    source_type: Literal["fixture", "zeek"]
    provenance: Literal["hand_authored_synthetic", "reviewed_synthetic_pcap", "qnx_lab_tap"]
    manifest_sha256: Fingerprint
    content_sha256: Fingerprint
    pcap_sha256: Fingerprint | None = None
    zeek_runtime_digest: Fingerprint | None = None
    # Sensor-asserted lab-tap manifest facts; null for every other provenance.
    tap_packet_count: int | None = Field(default=None, ge=1)
    tap_payload_bytes: Literal[0] | None = None
    record_count: int = Field(ge=1, le=10000)
    synthetic_start_at: AwareDatetime
    synthetic_end_at: AwareDatetime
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
    # Offered only to sensors declared as synthetic PCAP replay (ADR-0049).
    pcap_inputs: tuple[ApprovedPcap, ...] = Field(default=(), max_length=32)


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
    clock_basis: Literal["registered_fixture", "zeek_ts"]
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
