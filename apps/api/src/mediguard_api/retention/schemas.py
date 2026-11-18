"""Closed approval and single-source intent contracts; no caller authority or clocks."""

from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, Field, field_validator

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.inventory.schemas import Rationale
from mediguard_api.workspace.schemas import no_controls

RetentionDays = Annotated[int, Field(strict=True, ge=1, le=3650)]


class RetentionPolicyPatch(RequestContract):
    version: int = Field(strict=True, ge=0, le=2**31 - 1)
    completed_source_days: RetentionDays | None
    rationale: Annotated[Rationale, AfterValidator(no_controls)]


class RetentionRunRequest(RequestContract):
    operation_id: UUID
    policy_version: int = Field(strict=True, ge=1, le=2**31 - 1)
    source_session_id: UUID


class RetentionRetry(RequestContract):
    expected_version: str = Field(strict=True, max_length=19, pattern=r"^[1-9][0-9]{0,18}$")

    @field_validator("expected_version")
    @classmethod
    def valid_version(cls, value: str) -> str:
        if int(value) > 2**63 - 1:
            raise ValueError("Run version is out of range")
        return value
