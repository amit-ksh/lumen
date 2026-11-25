from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.models import Role
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.baselines.models import (
    Baseline,
    BaselineDomain,
    BaselinePeer,
    BaselineRevision,
    BaselineService,
    BaselineState,
)
from mediguard_api.baselines.schemas import (
    BaselineContext,
    BaselinePublish,
    DomainView,
    PeerView,
    RevisionHeader,
    RevisionView,
    ServiceView,
)
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import Device
from mediguard_api.inventory.service import editable, find_device, writable_segment
from mediguard_api.retention.guards import require_retained_configuration
from mediguard_api.tenancy.repository import TenantScope, find_user


def find_baseline(session: Session, scope: TenantScope, baseline_id: UUID) -> Baseline:
    row = session.scalar(
        select(Baseline).where(Baseline.tenant_id == scope.tenant_id, Baseline.id == baseline_id)
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return row


def find_revision(
    session: Session, scope: TenantScope, baseline_id: UUID, revision_id: UUID
) -> BaselineRevision:
    row = session.scalar(
        select(BaselineRevision).where(
            BaselineRevision.tenant_id == scope.tenant_id,
            BaselineRevision.baseline_id == baseline_id,
            BaselineRevision.id == revision_id,
        )
    )
    if row is None:
        raise ApiError(404, "not_found", "Resource not found")
    return row


def snapshot_view(session: Session, scope: TenantScope, revision: BaselineRevision) -> RevisionView:
    if revision.tenant_id != scope.tenant_id:
        raise ApiError(404, "not_found", "Resource not found")
    require_retained_configuration(revision.erasure_id)
    peers = list(
        session.scalars(
            select(BaselinePeer)
            .where(
                BaselinePeer.tenant_id == scope.tenant_id, BaselinePeer.revision_id == revision.id
            )
            .order_by(BaselinePeer.address)
            .limit(101)
        )
    )
    services = list(
        session.scalars(
            select(BaselineService)
            .where(
                BaselineService.tenant_id == scope.tenant_id,
                BaselineService.revision_id == revision.id,
            )
            .order_by(
                BaselineService.peer_address.nulls_first(),
                BaselineService.transport,
                BaselineService.port.nulls_first(),
                BaselineService.service.nulls_first(),
            )
            .limit(101)
        )
    )
    domains = (
        list(
            session.scalars(
                select(BaselineDomain)
                .where(
                    BaselineDomain.tenant_id == scope.tenant_id,
                    BaselineDomain.revision_id == revision.id,
                )
                .order_by(BaselineDomain.suffix)
                .limit(101)
            )
        )
        if revision.domain_count
        else []
    )
    if (
        len(peers) != revision.peer_count
        or len(services) != revision.service_count
        or len(domains) != revision.domain_count
    ):
        raise ApiError(503, "baseline_snapshot_unavailable", "Baseline snapshot is unavailable")
    return RevisionView(
        **RevisionHeader.model_validate(revision).model_dump(),
        peers=[PeerView.model_validate(row) for row in peers],
        services=[ServiceView.model_validate(row) for row in services],
        approved_domains=[DomainView.model_validate(row) for row in domains],
    )


def publish_baseline(
    session: Session,
    scope: TenantScope,
    actor_id: UUID,
    device_id: UUID,
    capture_segment_id: UUID,
    payload: BaselinePublish,
    now: datetime,
    request_id: UUID,
    *,
    baseline_id: UUID | None = None,
    revision_id: UUID | None = None,
) -> BaselineRevision:
    lock_tenant(session, scope, write=True)
    actor = find_user(session, scope, actor_id)
    if actor is None or not actor.active or actor.role is not Role.ADMIN:
        raise ApiError(403, "forbidden", "Administrator role required")
    device = find_device(session, scope, device_id)
    editable(device)
    writable_segment(session, scope, capture_segment_id)
    owner_id = payload.owner_user_id or actor_id
    owner = find_user(session, scope, owner_id)
    if owner is None:
        raise ApiError(404, "not_found", "Resource not found")
    if not owner.active:
        raise ApiError(422, "inactive_owner", "Baseline owner must be active")
    for peer in payload.peers:
        if peer.peer_device_id is not None:
            editable(find_device(session, scope, peer.peer_device_id))
    parent = session.scalar(
        select(Baseline).where(
            Baseline.tenant_id == scope.tenant_id,
            Baseline.device_id == device_id,
            Baseline.capture_segment_id == capture_segment_id,
        )
    )
    current = parent.version if parent else 0
    if current != payload.expected_version:
        raise ApiError(409, "version_conflict", "The baseline changed; refresh and retry")
    if parent is None and payload.state is BaselineState.RETIRED:
        raise ApiError(409, "baseline_not_configured", "No baseline is configured to retire")
    start = payload.effective_from or now
    if start < now:
        raise ApiError(422, "backdated_baseline", "Baseline start cannot precede server time")
    if payload.effective_until is not None and payload.effective_until <= start:
        raise ApiError(422, "invalid_baseline_interval", "Baseline end must follow its start")
    if now < device.created_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    connection_limit = (
        None if payload.connection_byte_limit is None else int(payload.connection_byte_limit)
    )
    domains: list[str] = list(payload.approved_domains or [])
    if parent is not None:
        previous = session.scalar(
            select(BaselineRevision).where(
                BaselineRevision.tenant_id == scope.tenant_id,
                BaselineRevision.baseline_id == parent.id,
                BaselineRevision.version == parent.version,
            )
        )
        if previous is None or previous.erasure_id is not None:
            raise ApiError(503, "baseline_snapshot_unavailable", "Baseline history is unavailable")
        if now < previous.recorded_at:
            raise ApiError(503, "clock_not_ready", "Server clock is not ready")
        if (
            payload.state is BaselineState.ACTIVE
            and "connection_byte_limit" not in payload.model_fields_set
        ):
            connection_limit = previous.connection_byte_limit
        if payload.state is BaselineState.ACTIVE and payload.approved_domains is None:
            # Immutable history: carry the prior snapshot's domains into the new revision.
            domains = (
                list(
                    session.scalars(
                        select(BaselineDomain.suffix)
                        .where(
                            BaselineDomain.tenant_id == scope.tenant_id,
                            BaselineDomain.revision_id == previous.id,
                        )
                        .order_by(BaselineDomain.suffix)
                        .limit(101)
                    )
                )
                if previous.domain_count
                else []
            )
            if len(domains) != previous.domain_count:
                raise ApiError(
                    503, "baseline_snapshot_unavailable", "Baseline history is unavailable"
                )
        parent.version += 1
    else:
        parent = Baseline(
            id=baseline_id or uuid4(),
            tenant_id=scope.tenant_id,
            device_id=device_id,
            capture_segment_id=capture_segment_id,
            version=1,
            created_at=now,
        )
        session.add(parent)
        session.flush()
    revision = BaselineRevision(
        id=revision_id or uuid4(),
        tenant_id=scope.tenant_id,
        baseline_id=parent.id,
        version=parent.version,
        state=payload.state,
        owner_user_id=owner_id,
        approved_by_user_id=actor_id,
        rationale=payload.rationale,
        recorded_at=now,
        effective_from=start,
        effective_until=payload.effective_until,
        peer_count=len(payload.peers),
        service_count=len(payload.services),
        domain_count=len(domains),
        connection_byte_limit=connection_limit,
    )
    session.add(revision)
    session.flush()
    for peer in payload.peers:
        session.add(
            BaselinePeer(tenant_id=scope.tenant_id, revision_id=revision.id, **peer.model_dump())
        )
    session.flush()  # Peer-scoped services must reference a durable peer in the same snapshot.
    for policy in payload.services:
        session.add(
            BaselineService(
                tenant_id=scope.tenant_id, revision_id=revision.id, **policy.model_dump()
            )
        )
    for suffix in domains:
        session.add(
            BaselineDomain(tenant_id=scope.tenant_id, revision_id=revision.id, suffix=suffix)
        )
    session.flush()
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor_id),
        action="baseline.retired"
        if payload.state is BaselineState.RETIRED
        else "baseline.published",
        resource_type="baseline",
        resource_id=revision.id,
        request_id=request_id,
        metadata=AuditMetadata(reason_code="baseline_approved"),
    )
    return revision


def effective_baseline(
    session: Session, scope: TenantScope, device_id: UUID, capture_segment_id: UUID, at: datetime
) -> BaselineContext:
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("Evaluation time must be timezone-aware")
    eligible_revision = (
        select(BaselineRevision.id)
        .where(
            BaselineRevision.tenant_id == Baseline.tenant_id,
            BaselineRevision.baseline_id == Baseline.id,
            BaselineRevision.effective_from <= at,
        )
        .order_by(BaselineRevision.version.desc())
        .limit(1)
        .correlate(Baseline)
        .scalar_subquery()
    )
    context = session.execute(
        select(Baseline, BaselineRevision, Device.id, Device.archived_at)
        .select_from(Baseline)
        .outerjoin(
            BaselineRevision,
            (BaselineRevision.tenant_id == Baseline.tenant_id)
            & (BaselineRevision.id == eligible_revision),
        )
        .outerjoin(
            Device,
            (Device.tenant_id == Baseline.tenant_id) & (Device.id == Baseline.device_id),
        )
        .where(
            Baseline.tenant_id == scope.tenant_id,
            Baseline.device_id == device_id,
            Baseline.capture_segment_id == capture_segment_id,
        )
    ).one_or_none()
    if context is None:
        return BaselineContext(
            baseline_id=None,
            published_version=0,
            status="not_configured",
            reason="missing",
            selected=None,
        )
    parent, revision, resolved_device_id, archived_at = context
    reason: Literal[
        "active", "missing", "not_yet_effective", "retired", "expired", "inventory_archived"
    ] = "not_yet_effective"
    if revision is not None:
        reason = (
            "inventory_archived"
            if resolved_device_id is None or (archived_at is not None and at >= archived_at)
            else "retired"
            if revision.state is BaselineState.RETIRED
            else "expired"
            if revision.effective_until is not None and at >= revision.effective_until
            else "active"
        )
    return BaselineContext(
        baseline_id=parent.id,
        published_version=parent.version,
        status="active" if reason == "active" else "not_configured",
        reason=reason,
        selected=snapshot_view(session, scope, revision) if revision is not None else None,
    )
