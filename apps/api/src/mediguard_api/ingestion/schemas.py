from datetime import datetime
from typing import Literal
from uuid import UUID

from mediguard_contracts.network import MAX_BATCH_RECORDS, MAX_LINE_BYTES, RecordKey
from pydantic import BaseModel, ConfigDict, Field, field_validator

from mediguard_api.auth.schemas import RequestContract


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
