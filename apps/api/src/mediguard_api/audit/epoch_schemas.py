"""Contract for reviewing a verified, age-eligible prefix of the local audit chain."""

from typing import Annotated

from pydantic import AwareDatetime, Field, field_validator, model_validator

from mediguard_api.audit.schemas import (
    AuditVerification,
    AuditView,
    Hash,
    Sequence,
    VerificationQuery,
)
from mediguard_api.retention.schemas import RetentionDays

Count = Annotated[int, Field(ge=0)]


class AuditEpochQuery(VerificationQuery):
    retention_days: RetentionDays

    @field_validator("retention_days", mode="before")
    @classmethod
    def bounded_days(cls, value: object) -> object:
        return VerificationQuery.bounded_limit(value)


class AuditEpochDependencies(AuditView):
    investigation_history: Count
    identity_retention_approvals: Count
    device_erasures: Count
    configuration_retention_approvals: Count
    configuration_erasures: Count
    positive_evidence_expiries: Count
    positive_evidence_erasure_runs: Count
    positive_erasure_chunks: Count
    source_retention_events: Count
    session_retention_events: Count
    credential_retention_events: Count
    heartbeat_retention_events: Count
    saved_filter_retention_events: Count
    investigation_hold_events: Count
    investigation_retirement_events: Count


class AuditEpochPrefix(AuditView):
    through_sequence: Sequence
    through_hash: Hash
    latest_occurred_at: AwareDatetime
    dependencies: AuditEpochDependencies


class AuditEpochPreview(AuditView):
    retention_days: RetentionDays
    cutoff: AwareDatetime
    verification: AuditVerification
    prefix: AuditEpochPrefix | None
    first_ineligible_sequence: Sequence | None

    @model_validator(mode="after")
    def verified_prefix(self) -> "AuditEpochPreview":
        prefix = self.prefix
        first_ineligible = self.first_ineligible_sequence
        if self.verification.status != "verified":
            if prefix is not None or first_ineligible is not None:
                raise ValueError("Unverified chain has no epoch preview")
            return self
        through = int(prefix.through_sequence) if prefix is not None else 0
        head = int(self.verification.head_sequence)
        if prefix is not None and (
            not 1 <= through <= head or prefix.latest_occurred_at > self.cutoff
        ):
            raise ValueError("Invalid epoch prefix")
        if through < head:
            if first_ineligible is None or int(first_ineligible) != through + 1:
                raise ValueError("Invalid first ineligible sequence")
        elif first_ineligible is not None or (
            prefix is not None and prefix.through_hash != self.verification.head_hash
        ):
            raise ValueError("Epoch prefix does not match the verified head")
        return self
