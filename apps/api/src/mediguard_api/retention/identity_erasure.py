"""Prepare the exact, read-only scope for approved identity retention."""

from hmac import compare_digest
from typing import Literal
from uuid import UUID

from pydantic import Field

from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.errors import ApiError
from mediguard_api.retention.configuration import configuration_fingerprint
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.identity import review
from mediguard_api.retention.identity_approval import Hash, receipt
from mediguard_api.retention.identity_binding import IdentityKind
from mediguard_api.retention.schemas import RetentionView

DeviceClearField = Literal["asset_tag", "name", "profile", "description", "archive_reason"]
PreservedField = Literal[
    "id",
    "tenant_id",
    "version",
    "created_at",
    "updated_at",
    "archived_at",
    "sensor_id",
    "capture_segment_id",
    "created_credential_id",
    "fixture_id",
    "simulation_run_id",
    "source_type",
    "provenance",
    "manifest_sha256",
    "content_sha256",
    "record_count",
    "synthetic_start_at",
    "synthetic_end_at",
]

DEVICE_CLEAR_FIELDS: tuple[DeviceClearField, ...] = (
    "asset_tag",
    "name",
    "profile",
    "description",
    "archive_reason",
)
DEVICE_PRESERVED_FIELDS: tuple[PreservedField, ...] = (
    "id",
    "tenant_id",
    "version",
    "created_at",
    "updated_at",
    "archived_at",
)
# Existing positive-evidence proofs commit to the complete source row.
SOURCE_PRESERVED_FIELDS: tuple[PreservedField, ...] = (
    "id",
    "tenant_id",
    "sensor_id",
    "capture_segment_id",
    "created_credential_id",
    "fixture_id",
    "simulation_run_id",
    "source_type",
    "provenance",
    "manifest_sha256",
    "content_sha256",
    "record_count",
    "synthetic_start_at",
    "synthetic_end_at",
    "created_at",
)


class IdentityErasurePlan(RetentionView):
    approval_id: UUID
    tenant_id: UUID
    kind: IdentityKind
    identity_id: UUID
    policy_version: int = Field(ge=1, le=2**31 - 1)
    review_sha256: Hash
    plan_sha256: Hash
    clear_fields: tuple[DeviceClearField, ...] = Field(max_length=5)
    preserved_fields: tuple[PreservedField, ...] = Field(min_length=6, max_length=15)
    execution_available: Literal[False] = False


def plan(context: AuthContext, operation_id: UUID) -> IdentityErasurePlan:
    """Bind the verified receipt to the still-current scope under tenant authority."""
    approved = receipt(context, operation_id)
    now = server_time(context.runtime.clock())
    if now < approved.approved_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    current = review(context, approved.kind, approved.identity_id, now=now)
    binding, timing = current.binding.review_sha256, current.timing
    if (
        current.approval.matching_id != approved.id
        or binding is None
        or not compare_digest(binding, approved.review_sha256)
        or timing.status != "age_reached"
        or timing.policy_version != approved.policy_version
        or timing.retention_days != approved.retention_days
        or timing.age_basis_at != approved.age_basis_at
        or timing.review_after != approved.review_after
    ):
        raise ApiError(
            409, "identity_erasure_review_changed", "The approved identity review changed"
        )
    is_device = approved.kind == "device"
    clear = DEVICE_CLEAR_FIELDS if is_device else ()
    preserve = DEVICE_PRESERVED_FIELDS if is_device else SOURCE_PRESERVED_FIELDS
    digest = configuration_fingerprint(
        ("identity-retention-erasure-plan-v1", approved.model_dump(), clear, preserve)
    )
    return IdentityErasurePlan(
        approval_id=approved.id,
        tenant_id=approved.tenant_id,
        kind=approved.kind,
        identity_id=approved.identity_id,
        policy_version=approved.policy_version,
        review_sha256=binding,
        plan_sha256=digest,
        clear_fields=clear,
        preserved_fields=preserve,
    )
