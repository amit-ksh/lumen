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
ERASURE_BATCH_LIMIT = 100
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
    session_receipt_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    session_receipt_sha256: Hash | None = None
    credential_receipt_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    credential_erasure_count: int | None = Field(
        default=None, ge=0, le=AUDIT_ENTRY_LIMIT * ERASURE_BATCH_LIMIT
    )
    credential_sha256: Hash | None = None
    heartbeat_receipt_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    heartbeat_erasure_count: int | None = Field(
        default=None, ge=0, le=AUDIT_ENTRY_LIMIT * ERASURE_BATCH_LIMIT
    )
    heartbeat_sha256: Hash | None = None
    saved_filter_receipt_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    saved_filter_erasure_count: int | None = Field(
        default=None, ge=0, le=AUDIT_ENTRY_LIMIT * ERASURE_BATCH_LIMIT
    )
    saved_filter_sha256: Hash | None = None
    investigation_hold_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    investigation_hold_sha256: Hash | None = None
    investigation_retirement_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    investigation_retirement_sha256: Hash | None = None
    positive_expiry_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    positive_expiry_sha256: Hash | None = None
    positive_erasure_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    positive_erasure_sha256: Hash | None = None
    positive_progress_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    positive_progress_sha256: Hash | None = None
    configuration_approval_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    configuration_approval_sha256: Hash | None = None
    configuration_erasure_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    configuration_erasure_sha256: Hash | None = None
    identity_approval_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    identity_approval_sha256: Hash | None = None
    device_erasure_count: int | None = Field(default=None, ge=0, le=AUDIT_ENTRY_LIMIT)
    device_erasure_sha256: Hash | None = None
    audit_epoch_seal_count: int | None = Field(default=None, ge=0, le=1)
    audit_epoch_seal_sha256: Hash | None = None

    @model_validator(mode="after")
    def validate_hashes(self) -> Self:
        if len(self.audit_hashes) % AUDIT_HASH_LENGTH:
            raise ValueError("Invalid audit hash sequence")
        if (self.session_receipt_count is None) != (self.session_receipt_sha256 is None):
            raise ValueError("Session receipt count and digest must appear together")
        for count, erased, digest in (
            (self.credential_receipt_count, self.credential_erasure_count, self.credential_sha256),
            (self.heartbeat_receipt_count, self.heartbeat_erasure_count, self.heartbeat_sha256),
            (
                self.saved_filter_receipt_count,
                self.saved_filter_erasure_count,
                self.saved_filter_sha256,
            ),
        ):
            if count is None:
                if erased is not None or digest is not None:
                    raise ValueError("Erasure coverage fields must appear together")
            elif erased is None or digest is None or erased > count * ERASURE_BATCH_LIMIT:
                raise ValueError("Invalid erasure coverage bounds")
        if (self.investigation_hold_count is None) != (self.investigation_hold_sha256 is None):
            raise ValueError("Investigation hold count and digest must appear together")
        if (self.investigation_retirement_count is None) != (
            self.investigation_retirement_sha256 is None
        ):
            raise ValueError("Investigation retirement count and digest must appear together")
        if (self.positive_expiry_count is None) != (self.positive_expiry_sha256 is None):
            raise ValueError("Positive evidence expiry count and digest must appear together")
        if (self.positive_erasure_count is None) != (self.positive_erasure_sha256 is None):
            raise ValueError("Positive evidence erasure count and digest must appear together")
        if (self.positive_erasure_count or 0) > (self.positive_expiry_count or 0):
            raise ValueError("Each evidence erasure requires a prior expiry approval")
        if (self.positive_progress_count is None) != (self.positive_progress_sha256 is None):
            raise ValueError("Positive evidence progress count and digest must appear together")
        if (self.positive_progress_count or 0) > (self.positive_erasure_count or 0):
            raise ValueError("Each progressed erasure requires a prior authorization")
        if (self.configuration_approval_count is None) != (
            self.configuration_approval_sha256 is None
        ):
            raise ValueError("Configuration approval count and digest must appear together")
        if (self.configuration_erasure_count is None) != (
            self.configuration_erasure_sha256 is None
        ):
            raise ValueError("Configuration erasure count and digest must appear together")
        if (self.configuration_erasure_count or 0) > (self.configuration_approval_count or 0):
            raise ValueError("Each configuration erasure requires an approval")
        if (self.identity_approval_count is None) != (self.identity_approval_sha256 is None):
            raise ValueError("Identity approval count and digest must appear together")
        if (self.device_erasure_count is None) != (self.device_erasure_sha256 is None):
            raise ValueError("Device erasure count and digest must appear together")
        if (self.device_erasure_count or 0) > (self.identity_approval_count or 0):
            raise ValueError("Each device erasure requires an identity approval")
        if (self.audit_epoch_seal_count is None) != (self.audit_epoch_seal_sha256 is None):
            raise ValueError("Audit epoch seal count and digest must appear together")
        approvals = (
            self.fence_count
            + (self.session_receipt_count or 0)
            + (self.credential_receipt_count or 0)
            + (self.heartbeat_receipt_count or 0)
            + (self.saved_filter_receipt_count or 0)
            + (self.investigation_hold_count or 0)
            + (self.investigation_retirement_count or 0)
            + (self.positive_expiry_count or 0)
            + (self.positive_erasure_count or 0)
            + (self.positive_progress_count or 0)
            + (self.configuration_approval_count or 0)
            + (self.configuration_erasure_count or 0)
            + (self.identity_approval_count or 0)
            + (self.device_erasure_count or 0)
            + (self.audit_epoch_seal_count or 0)
        )
        if approvals > len(self.audit_hashes) // AUDIT_HASH_LENGTH:
            raise ValueError("Retention approvals must be represented in the audit sequence")
        return self


class RecoveryRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    version: Literal[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
    tenants: tuple[TenantRecord, ...] = Field(min_length=1, max_length=TENANT_LIMIT)

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        tenants = [entry.tenant_id for entry in self.tenants]
        if tenants != sorted(set(tenants)):
            raise ValueError("Invalid recovery tenant scope")
        if any(
            (entry.session_receipt_count is not None) != (self.version >= 2)
            for entry in self.tenants
        ):
            raise ValueError("Session receipt coverage does not match the recovery record version")
        if any(
            (entry.credential_receipt_count is not None) != (self.version >= 3)
            for entry in self.tenants
        ):
            raise ValueError("Credential coverage does not match the recovery record version")
        if any(
            (entry.heartbeat_receipt_count is not None) != (self.version >= 4)
            for entry in self.tenants
        ):
            raise ValueError("Heartbeat coverage does not match the recovery record version")
        if any(
            (entry.saved_filter_receipt_count is not None) != (self.version >= 5)
            for entry in self.tenants
        ):
            raise ValueError("Saved filter coverage does not match the recovery record version")
        if any(
            (entry.investigation_hold_count is not None) != (self.version >= 6)
            for entry in self.tenants
        ):
            raise ValueError(
                "Investigation hold coverage does not match the recovery record version"
            )
        if any(
            (entry.investigation_retirement_count is not None) != (self.version >= 7)
            for entry in self.tenants
        ):
            raise ValueError(
                "Investigation retirement coverage does not match the recovery record version"
            )
        if any(
            (entry.positive_expiry_count is not None) != (self.version >= 9)
            for entry in self.tenants
        ):
            raise ValueError("Positive evidence expiry coverage does not match the recovery format")
        if any(
            (entry.positive_erasure_count is not None) != (self.version >= 10)
            for entry in self.tenants
        ):
            raise ValueError(
                "Positive evidence erasure coverage does not match the recovery format"
            )
        if any(
            (entry.positive_progress_count is not None) != (self.version >= 11)
            for entry in self.tenants
        ):
            raise ValueError("Erasure progress coverage does not match the recovery record version")
        if any(
            (entry.configuration_approval_count is not None) != (self.version >= 12)
            for entry in self.tenants
        ):
            raise ValueError("Configuration approval coverage does not match the recovery format")
        if any(
            (entry.configuration_erasure_count is not None) != (self.version >= 13)
            for entry in self.tenants
        ):
            raise ValueError("Configuration erasure coverage does not match the recovery format")
        if any(
            (entry.identity_approval_count is not None) != (self.version >= 14)
            for entry in self.tenants
        ):
            raise ValueError("Identity approval coverage does not match the recovery format")
        if any(
            (entry.device_erasure_count is not None) != (self.version >= 15)
            for entry in self.tenants
        ):
            raise ValueError("Device erasure coverage does not match the recovery format")
        if any(
            (entry.audit_epoch_seal_count is not None) != (self.version >= 16)
            for entry in self.tenants
        ):
            raise ValueError("Audit epoch seal coverage does not match the recovery format")
        if (
            sum(len(entry.audit_hashes) for entry in self.tenants)
            > RECORD_AUDIT_LIMIT * AUDIT_HASH_LENGTH
        ):
            raise ValueError("Recovery audit limit exceeded")
        return self

    def canonical_bytes(self) -> bytes:
        return json.dumps(
            self.model_dump(mode="json", exclude_none=True),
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
