"""Build a bounded preview for removing the content of an approved historical revision."""

from uuid import UUID

from pydantic import Field

from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.baselines.schemas import RevisionView as BaselineRevisionView
from mediguard_api.errors import ApiError
from mediguard_api.retention.configuration import (
    ConfigurationKind,
    SelectionWindow,
    configuration_fingerprint,
    read_publication,
    review,
)
from mediguard_api.retention.configuration_approval import Hash, receipt
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.schemas import RetentionView


class ConfigurationErasurePlan(RetentionView):
    approval_id: UUID
    tenant_id: UUID
    kind: ConfigurationKind
    revision_id: UUID
    parent_id: UUID
    revision_version: int = Field(ge=1, le=2**31 - 1)
    policy_version: int = Field(ge=1, le=2**31 - 1)
    selection_window: SelectionWindow | None
    peer_rows: int = Field(ge=0, le=100)
    service_rows: int = Field(ge=0, le=100)
    plan_sha256: Hash


def plan(context: AuthContext, operation_id: UUID) -> ConfigurationErasurePlan:
    # The browser authorization transaction holds the shared tenant lock.
    approved = receipt(context, operation_id)
    now = server_time(context.runtime.clock())
    if now < approved.approved_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    reviewed = review(context, approved.kind, approved.revision_id, now=now)
    if reviewed.timing.status != "age_reached" or reviewed.matching_approval_id != approved.id:
        raise ApiError(
            409, "configuration_erasure_review_changed", "The approved configuration review changed"
        )

    publication = read_publication(
        context.session,
        context.identity.scope,
        approved.kind,
        approved.parent_id,
        approved.revision_id,
    )
    peers = len(publication.peers) if isinstance(publication, BaselineRevisionView) else 0
    services = len(publication.services) if isinstance(publication, BaselineRevisionView) else 0
    window = reviewed.selection_window
    digest = configuration_fingerprint(
        (
            "configuration-retention-erasure-plan-v1",
            approved.model_dump(mode="python"),
            (window.start, window.until) if window is not None else None,
            publication.model_dump(mode="python"),
        )
    )
    return ConfigurationErasurePlan(
        approval_id=approved.id,
        tenant_id=approved.tenant_id,
        kind=approved.kind,
        revision_id=approved.revision_id,
        parent_id=approved.parent_id,
        revision_version=publication.version,
        policy_version=approved.policy_version,
        selection_window=window,
        peer_rows=peers,
        service_rows=services,
        plan_sha256=digest,
    )
