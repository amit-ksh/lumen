"""Read the evidence and source-time pins for an owned configuration revision."""

import json
from datetime import datetime, timedelta
from hashlib import sha256
from ipaddress import IPv4Address, IPv6Address
from typing import Annotated, Literal
from uuid import UUID

from mediguard_contracts.fixture_catalog import ApprovedFixture, approved_fixtures
from pydantic import AwareDatetime, Field
from sqlalchemy import and_, false, func, literal, or_, select, text, true
from sqlalchemy.orm import Session, aliased

from mediguard_api.audit.models import AuditEvent
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.baselines.models import Baseline, BaselineRevision
from mediguard_api.baselines.schemas import RevisionView as BaselineRevisionView
from mediguard_api.baselines.service import snapshot_view
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import EventIdentityCandidate, NetworkEvent
from mediguard_api.inventory.models import Device, DeviceMapping, MappingRevision
from mediguard_api.inventory.schemas import RevisionView as MappingRevisionView
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.guards import require_retained_configuration, source_is_active
from mediguard_api.retention.models import ConfigurationRetentionApproval, RetentionPolicyRevision
from mediguard_api.retention.schemas import RetentionDays, RetentionView
from mediguard_api.sources.models import SourceSession
from mediguard_api.tenancy.repository import TenantScope

ConfigurationKind = Literal["baseline", "mapping"]
ConfigurationTimingStatus = Literal[
    "policy_disabled", "awaiting_supersession", "age_not_reached", "age_reached"
]


class ConfigurationTiming(RetentionView):
    status: ConfigurationTimingStatus
    policy_version: int = Field(ge=0, le=2**31 - 1)
    retention_days: RetentionDays | None
    age_basis_at: AwareDatetime | None
    review_after: AwareDatetime | None
    review_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None


class SelectionWindow(RetentionView):
    start: AwareDatetime
    until: AwareDatetime | None


class ConfigurationReview(RetentionView):
    kind: ConfigurationKind
    tenant_id: UUID
    parent_id: UUID
    revision_id: UUID
    device_id: UUID
    capture_segment_id: UUID
    version: int = Field(ge=1, le=2**31 - 1)
    published_version: int = Field(ge=1, le=2**31 - 1)
    state: Literal["active", "retired"]
    recorded_at: AwareDatetime
    selection_window: SelectionWindow | None
    selected_now: bool
    has_retained_events: bool
    has_identity_candidates: bool
    has_truncated_candidate_evidence: bool
    has_overlapping_source: bool
    overlapping_reviewed_fixtures: int = Field(ge=0, le=32)
    timing: ConfigurationTiming
    matching_approval_id: UUID | None
    latest_approval_id: UUID | None


def _binding_value(value: object) -> str:
    if isinstance(value, datetime):
        return server_time(value).isoformat(timespec="microseconds")
    if isinstance(value, (UUID, IPv4Address, IPv6Address)):
        return str(value)
    raise TypeError("Unsupported configuration review binding value")


def configuration_fingerprint(facts: object) -> str:
    canonical = json.dumps(
        facts, ensure_ascii=True, sort_keys=True, separators=(",", ":"), default=_binding_value
    )
    return sha256(canonical.encode("ascii")).hexdigest()


def read_publication(
    session: Session,
    scope: TenantScope,
    kind: ConfigurationKind,
    parent_id: UUID,
    revision_id: UUID,
) -> BaselineRevisionView | MappingRevisionView:
    """Read the exact owned publication under a tenant lock or recovery snapshot."""
    if kind == "baseline":
        baseline = session.scalar(
            select(BaselineRevision).where(
                BaselineRevision.tenant_id == scope.tenant_id,
                BaselineRevision.baseline_id == parent_id,
                BaselineRevision.id == revision_id,
            )
        )
        if baseline is not None:
            return snapshot_view(session, scope, baseline)
    else:
        mapping = session.scalar(
            select(MappingRevision).where(
                MappingRevision.tenant_id == scope.tenant_id,
                MappingRevision.mapping_id == parent_id,
                MappingRevision.id == revision_id,
            )
        )
        if mapping is not None:
            require_retained_configuration(mapping.erasure_id)
            return MappingRevisionView.model_validate(mapping)
    raise ApiError(503, "configuration_review_unavailable", "Configuration history is unavailable")


def _pinned_publication(view: BaselineRevisionView | MappingRevisionView) -> dict[str, object]:
    """Bind the review-v1 publication fields; later fields count only once they hold data.

    `approved_domains` arrived after review v1 (ADR-0047). Empty, it is left out so a digest
    issued before the upgrade still matches; populated, it is bound, so a fresh review is needed.
    """
    publication = view.model_dump(mode="python")
    if not publication.get("approved_domains", True):
        del publication["approved_domains"]
    return publication


def review(
    context: AuthContext, kind: ConfigurationKind, revision_id: UUID, *, now: datetime | None = None
) -> ConfigurationReview:
    require_admin(context)
    tenant = context.identity.scope.tenant_id
    session = context.session
    now = server_time(context.runtime.clock() if now is None else now)
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    parent: type[Baseline] | type[DeviceMapping]
    revision: type[BaselineRevision] | type[MappingRevision]
    related: type[BaselineRevision] | type[MappingRevision]
    if kind == "baseline":
        other_baseline = aliased(BaselineRevision)
        parent, revision, related = Baseline, BaselineRevision, other_baseline
        parent_id, other_parent_id = BaselineRevision.baseline_id, other_baseline.baseline_id
        event_revision = NetworkEvent.baseline_revision_id
    else:
        other_mapping = aliased(MappingRevision)
        parent, revision, related = DeviceMapping, MappingRevision, other_mapping
        parent_id, other_parent_id = MappingRevision.mapping_id, other_mapping.mapping_id
        event_revision = NetworkEvent.mapping_revision_id

    address = MappingRevision.address if kind == "mapping" else literal(None)

    # Both selectors rank version before applying state, address and declared expiry.
    history = select(related.id).where(related.tenant_id == tenant, other_parent_id == parent.id)
    successor = (
        history.with_only_columns(
            related.id, related.version, related.effective_from, related.recorded_at
        )
        .where(related.version > revision.version)
        .order_by(related.effective_from, related.recorded_at.desc(), related.version.desc())
        .limit(1)
        .correlate(parent, revision)
        .lateral()
    )
    selected = (
        select(
            parent.id.label("parent_id"),
            parent.device_id,
            parent.capture_segment_id,
            Device.archived_at,
            parent.version.label("published_version"),
            revision.version,
            revision.state,
            revision.recorded_at,
            revision.erasure_id,
            revision.effective_from.label("window_start"),
            revision.effective_until.label("declared_end"),
            address.label("mapping_address"),
            successor.c.id.label("successor_id"),
            successor.c.version.label("successor_version"),
            successor.c.effective_from.label("window_until"),
            successor.c.recorded_at.label("successor_recorded_at"),
            history.with_only_columns(
                and_(func.count() == parent.version, func.max(related.version) == parent.version)
            )
            .correlate(parent)
            .scalar_subquery()
            .label("complete_history"),
        )
        .select_from(parent)
        .join(revision, (revision.tenant_id == parent.tenant_id) & (parent_id == parent.id))
        .join(Device, (Device.tenant_id == parent.tenant_id) & (Device.id == parent.device_id))
        .outerjoin(successor, true())
        .where(parent.tenant_id == tenant, revision.id == revision_id)
        .subquery()
    )
    head = selected.c
    observed = select(NetworkEvent.id).where(
        NetworkEvent.tenant_id == tenant,
        NetworkEvent.device_id == head.device_id,
        event_revision == revision_id,
    )
    candidates = select(EventIdentityCandidate.event_id).where(
        EventIdentityCandidate.tenant_id == tenant,
        EventIdentityCandidate.mapping_revision_id == revision_id,
    )
    # Later publications may shorten the current window after ambiguity was recorded.
    truncated = select(NetworkEvent.id).where(
        NetworkEvent.tenant_id == tenant,
        NetworkEvent.capture_segment_id == head.capture_segment_id,
        NetworkEvent.candidates_truncated.is_(True),
        head.state == "active",
        NetworkEvent.origin_ip == head.mapping_address,
        NetworkEvent.observed_at >= head.window_start,
        or_(head.declared_end.is_(None), NetworkEvent.observed_at < head.declared_end),
    )
    sources = select(SourceSession.id).where(
        SourceSession.tenant_id == tenant,
        SourceSession.capture_segment_id == head.capture_segment_id,
        source_is_active(tenant, SourceSession.id),
        SourceSession.synthetic_end_at >= head.window_start,
        or_(
            head.window_until.is_(None),
            (head.window_until > head.window_start)
            & (SourceSession.synthetic_start_at < head.window_until),
        ),
    )
    policy = (
        select(
            RetentionPolicyRevision.version.label("policy_version"),
            RetentionPolicyRevision.configuration_revision_days.label("retention_days"),
            RetentionPolicyRevision.approved_at.label("policy_approved_at"),
            RetentionPolicyRevision.approved_by.label("policy_approved_by"),
            RetentionPolicyRevision.rationale.label("policy_rationale"),
        )
        .where(RetentionPolicyRevision.tenant_id == tenant)
        .order_by(RetentionPolicyRevision.version.desc())
        .limit(1)
        .subquery()
    )
    row = session.execute(
        select(
            selected,
            policy,
            observed.correlate(selected).exists().label("has_retained_events"),
            (candidates.exists() if kind == "mapping" else false()).label(
                "has_identity_candidates"
            ),
            (truncated.correlate(selected).exists() if kind == "mapping" else false()).label(
                "has_truncated_candidate_evidence"
            ),
            sources.correlate(selected).exists().label("has_overlapping_source"),
        ).select_from(selected.outerjoin(policy, true()))
    ).one_or_none()
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    require_retained_configuration(row.erasure_id)
    if (
        not row.complete_history
        or row.recorded_at > now
        or (row.successor_recorded_at is not None and row.successor_recorded_at > now)
        or (row.policy_approved_at is not None and row.policy_approved_at > now)
    ):
        raise ApiError(
            503, "configuration_review_unavailable", "Configuration history is unavailable"
        )

    start, until = row.window_start, row.window_until
    window = SelectionWindow(start=start, until=until) if until is None or start < until else None
    status: ConfigurationTimingStatus = "policy_disabled"
    age_basis = review_after = None
    if row.retention_days is not None:
        status = "awaiting_supersession"
        if until is not None and until <= now:
            age_basis = server_time(max(until, row.recorded_at, row.successor_recorded_at))
            try:
                review_after = age_basis + timedelta(days=row.retention_days)
            except OverflowError:
                raise ApiError(
                    503, "configuration_review_unavailable", "Configuration timing is unavailable"
                ) from None
            status = "age_reached" if now >= review_after else "age_not_reached"

    catalogue: tuple[ApprovedFixture, ...] = ()
    if window is not None or age_basis is not None:
        try:
            catalogue = approved_fixtures()
        except (OSError, ValueError):
            raise ApiError(
                503,
                "configuration_review_unavailable",
                "The reviewed source catalogue is unavailable",
            ) from None
    reviewed = (
        sum(
            fixture.synthetic_end_at >= start
            and (until is None or fixture.synthetic_start_at < until)
            for fixture in catalogue
        )
        if window is not None
        else 0
    )
    fingerprint = None
    if age_basis is not None and not any(
        (
            row.has_retained_events,
            row.has_identity_candidates,
            row.has_truncated_candidate_evidence,
            row.has_overlapping_source,
            reviewed,
        )
    ):
        binding = {
            "encoding": "configuration-retention-review-v1",
            "scope": (tenant, kind, row.parent_id, row.device_id, row.capture_segment_id),
            "publication": _pinned_publication(
                read_publication(session, context.identity.scope, kind, row.parent_id, revision_id)
            ),
            "history": (row.published_version, row.archived_at),
            "successor": (
                row.successor_id,
                row.successor_version,
                until,
                row.successor_recorded_at,
            ),
            "policy": (
                row.policy_version,
                row.retention_days,
                row.policy_approved_at,
                row.policy_approved_by,
                row.policy_rationale,
            ),
            "clock": (age_basis, review_after),
            "catalogue": [
                fixture.model_dump(mode="python")
                for fixture in sorted(catalogue, key=lambda entry: entry.fixture_id)
            ],
        }
        fingerprint = configuration_fingerprint(binding)

    approval = ConfigurationRetentionApproval
    revision_column = (
        approval.baseline_revision_id if kind == "baseline" else approval.mapping_revision_id
    )
    approved = select(approval.id).where(
        approval.tenant_id == tenant,
        approval.parent_id == row.parent_id,
        revision_column == revision_id,
    )
    latest = session.scalar(
        approved.join(
            AuditEvent, (AuditEvent.tenant_id == tenant) & (AuditEvent.id == approval.audit_id)
        )
        .order_by(AuditEvent.sequence.desc())
        .limit(1)
    )
    matching = (
        session.scalar(approved.where(approval.review_sha256 == fingerprint))
        if latest is not None and fingerprint is not None
        else None
    )
    return ConfigurationReview(
        kind=kind,
        tenant_id=tenant,
        parent_id=row.parent_id,
        revision_id=revision_id,
        device_id=row.device_id,
        capture_segment_id=row.capture_segment_id,
        version=row.version,
        published_version=row.published_version,
        state=row.state,
        recorded_at=row.recorded_at,
        selection_window=window,
        selected_now=window is not None and start <= now and (until is None or now < until),
        has_retained_events=row.has_retained_events,
        has_identity_candidates=row.has_identity_candidates,
        has_truncated_candidate_evidence=row.has_truncated_candidate_evidence,
        has_overlapping_source=row.has_overlapping_source,
        overlapping_reviewed_fixtures=reviewed,
        matching_approval_id=matching,
        latest_approval_id=latest,
        timing=ConfigurationTiming(
            status=status,
            policy_version=row.policy_version or 0,
            retention_days=row.retention_days,
            age_basis_at=age_basis,
            review_after=review_after,
            review_sha256=fingerprint,
        ),
    )
