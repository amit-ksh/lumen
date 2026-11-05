from datetime import datetime
from typing import Literal
from uuid import UUID

from mediguard_contracts.fixture_catalog import ApprovedFixture
from mediguard_contracts.network import Fingerprint, RecordKey
from pydantic import BaseModel, ConfigDict, Field, field_validator

from mediguard_api.auth.schemas import RequestContract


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
