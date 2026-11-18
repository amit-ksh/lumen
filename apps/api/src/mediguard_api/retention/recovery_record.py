"""Bounded portable retention coverage evidence."""

import hmac
import json
import re
from hashlib import sha256
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

TENANT_LIMIT = 100
FENCE_LIMIT = 10_000
AUDIT_ENTRY_LIMIT = 10_000
AUDIT_HASH_LENGTH = 64
RECORD_AUDIT_LIMIT = 30_000
RECORD_BYTE_LIMIT = 2_097_152
Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class RecoveryBlocked(Exception):
    """A closed failure code for the offline retention recovery check."""


class TenantRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    tenant_id: UUID
    audit_hashes: str = Field(
        max_length=AUDIT_ENTRY_LIMIT * AUDIT_HASH_LENGTH, pattern=r"^[0-9a-f]*$"
    )
    fence_count: int = Field(ge=0, le=FENCE_LIMIT)
    binding_sha256: Hash

    @model_validator(mode="after")
    def validate_hashes(self) -> Self:
        if len(self.audit_hashes) % AUDIT_HASH_LENGTH:
            raise ValueError("Invalid audit hash sequence")
        if self.fence_count > len(self.audit_hashes) // AUDIT_HASH_LENGTH:
            raise ValueError("Fence approvals must be represented in the audit sequence")
        return self


class RecoveryRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    version: Literal[1]
    tenants: tuple[TenantRecord, ...] = Field(min_length=1, max_length=TENANT_LIMIT)

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        tenants = [entry.tenant_id for entry in self.tenants]
        if tenants != sorted(set(tenants)):
            raise ValueError("Invalid recovery tenant scope")
        if (
            sum(len(entry.audit_hashes) for entry in self.tenants)
            > RECORD_AUDIT_LIMIT * AUDIT_HASH_LENGTH
        ):
            raise ValueError("Recovery audit limit exceeded")
        return self

    def canonical_bytes(self) -> bytes:
        return json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode("ascii")


def read_record(content: bytes, trusted_digest: str) -> RecoveryRecord:
    if not re.fullmatch(r"[0-9a-f]{64}", trusted_digest):
        raise RecoveryBlocked("trusted_recovery_digest_required")
    if len(content) > RECORD_BYTE_LIMIT:
        raise RecoveryBlocked("recovery_record_limit")
    if not hmac.compare_digest(sha256(content).hexdigest(), trusted_digest):
        raise RecoveryBlocked("recovery_record_digest_mismatch")
    try:
        record = RecoveryRecord.model_validate_json(content)
    except ValidationError:
        raise RecoveryBlocked("invalid_recovery_record") from None
    if record.canonical_bytes() != content:
        raise RecoveryBlocked("invalid_recovery_record")
    return record
