"""Bounded tenant-local dependency review for positive source evidence."""

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from uuid import UUID

from sqlalchemy import and_, func, literal, or_, select, true, tuple_, union_all
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    INVESTIGATION_ERASURE_ACTION,
    INVESTIGATION_ERASURE_RESOURCE,
    verify_chain,
)
from mediguard_api.detection.models import (
    AlertMatch,
    IncidentAlert,
    NetworkAlert,
    NetworkIncident,
    RuleEvaluation,
    RuleTask,
)
from mediguard_api.detection.temporal_models import FailureWindowAnchor, SourceWindowClock
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import EvaluationJob, IngestBatch, NetworkEvent
from mediguard_api.investigations.models import (
    InvestigationHoldRevision,
    InvestigationRetirement,
    ManualIncidentAlert,
)
from mediguard_api.retention.eligibility import (
    current_policy,
    server_time,
    source_completion,
    source_ready_at,
)
from mediguard_api.retention.guards import source_is_active
from mediguard_api.retention.investigation_recovery import retirement_binding
from mediguard_api.retention.models import PositiveEvidenceExpiry, PositiveEvidenceExpirySource
from mediguard_api.retention.recovery_record import RecoveryBlocked
from mediguard_api.retention.schemas import (
    POSITIVE_REVIEW_LIMIT,
    PositiveEvidenceReview,
    PositiveEvidenceTiming,
    PositiveTimingStatus,
)
from mediguard_api.sources.models import SourceCompletion, SourceSession
from mediguard_api.tenancy.repository import TenantScope


def _unavailable() -> ApiError:
    return ApiError(
        503, "retention_evidence_unavailable", "Positive evidence dependencies are unavailable"
    )


def _dependencies(session: Session, tenant: UUID, source: UUID) -> dict[str, set[UUID]]:
    walk = (
        select(literal("source").label("kind"), SourceSession.id.label("node_id"))
        .where(SourceSession.tenant_id == tenant, SourceSession.id == source)
        .cte("positive_scope", recursive=True)
    )
    matches = (
        select(AlertMatch.alert_id)
        .join(
            RuleEvaluation,
            and_(RuleEvaluation.tenant_id == tenant, RuleEvaluation.id == AlertMatch.evaluation_id),
        )
        .join(
            NetworkEvent,
            and_(NetworkEvent.tenant_id == tenant, NetworkEvent.id == RuleEvaluation.event_id),
        )
        .where(AlertMatch.tenant_id == tenant)
        .correlate(walk)
    )
    groups = select(IncidentAlert.alert_id).where(IncidentAlert.tenant_id == tenant).correlate(walk)
    adjacent = union_all(
        matches.with_only_columns(
            literal("alert").label("kind"), AlertMatch.alert_id.label("node_id")
        )
        .where(walk.c.kind == "source", NetworkEvent.source_session_id == walk.c.node_id)
        .distinct(),
        matches.with_only_columns(literal("source"), NetworkEvent.source_session_id)
        .where(walk.c.kind == "alert", AlertMatch.alert_id == walk.c.node_id)
        .distinct(),
        groups.with_only_columns(literal("network"), IncidentAlert.incident_id).where(
            walk.c.kind == "alert", IncidentAlert.alert_id == walk.c.node_id
        ),
        groups.with_only_columns(literal("alert"), IncidentAlert.alert_id).where(
            walk.c.kind == "network", IncidentAlert.incident_id == walk.c.node_id
        ),
    ).lateral("adjacent")
    walk = walk.union(
        select(adjacent.c.kind, adjacent.c.node_id).select_from(walk.join(adjacent, true()))
    )
    rows = session.execute(
        select(walk.c.kind, walk.c.node_id).limit(POSITIVE_REVIEW_LIMIT + 1)
    ).all()
    if not rows:
        raise ApiError(404, "not_found", "Resource not found")
    if len(rows) > POSITIVE_REVIEW_LIMIT:
        raise ApiError(
            503, "retention_evidence_scope_limit", "Positive evidence review scope is too large"
        )
    result: defaultdict[str, set[UUID]] = defaultdict(set)
    for kind, identifier in rows:
        result[kind].add(identifier)
    return result


def _validate_memberships(
    session: Session,
    tenant: UUID,
    sources: set[UUID],
    alerts: set[UUID],
    cases: set[UUID],
    *,
    retained_positive_expiry: UUID | None = None,
) -> None:
    evaluations = (
        select(RuleEvaluation.id)
        .join(
            NetworkEvent,
            and_(NetworkEvent.tenant_id == tenant, NetworkEvent.id == RuleEvaluation.event_id),
        )
        .where(
            RuleEvaluation.tenant_id == tenant,
            RuleEvaluation.outcome == "matched",
            NetworkEvent.source_session_id.in_(sources),
            ~select(AlertMatch.evaluation_id)
            .where(AlertMatch.tenant_id == tenant, AlertMatch.evaluation_id == RuleEvaluation.id)
            .exists(),
        )
    )
    anchors = select(FailureWindowAnchor.event_id).where(
        FailureWindowAnchor.tenant_id == tenant,
        FailureWindowAnchor.source_session_id.in_(sources),
        FailureWindowAnchor.qualifying_count >= 5,
        ~select(AlertMatch.evaluation_id)
        .where(
            AlertMatch.tenant_id == tenant,
            AlertMatch.evaluation_id == FailureWindowAnchor.evaluation_id,
        )
        .exists(),
    )
    if session.scalar(select(or_(evaluations.exists(), anchors.exists()))):
        raise _unavailable()
    if not alerts:
        return

    match_count = (
        select(func.count())
        .select_from(AlertMatch)
        .where(AlertMatch.tenant_id == tenant, AlertMatch.alert_id == NetworkAlert.id)
        .scalar_subquery()
    )
    native_group = (
        select(IncidentAlert.alert_id)
        .join(
            NetworkIncident,
            and_(
                NetworkIncident.tenant_id == tenant, NetworkIncident.id == IncidentAlert.incident_id
            ),
        )
        .where(
            IncidentAlert.tenant_id == tenant,
            IncidentAlert.alert_id == NetworkAlert.id,
            NetworkAlert.evidence_expiry_id.is_not_distinct_from(
                NetworkIncident.evidence_expiry_id
            ),
            tuple_(
                NetworkIncident.device_id,
                NetworkIncident.responder_ip,
                NetworkIncident.responder_port,
                NetworkIncident.transport,
                NetworkIncident.bucket_at,
            )
            == tuple_(
                NetworkAlert.device_id,
                NetworkAlert.responder_ip,
                NetworkAlert.responder_port,
                NetworkAlert.transport,
                NetworkAlert.bucket_at,
            ),
        )
        .exists()
    )
    broken_alert = select(NetworkAlert.id).where(
        NetworkAlert.tenant_id == tenant,
        NetworkAlert.id.in_(alerts),
        or_(NetworkAlert.match_count != match_count, ~native_group),
    )
    alert_count = (
        select(func.count())
        .select_from(IncidentAlert)
        .where(IncidentAlert.tenant_id == tenant, IncidentAlert.incident_id == NetworkIncident.id)
        .scalar_subquery()
    )
    broken_case = select(NetworkIncident.id).where(
        NetworkIncident.tenant_id == tenant,
        NetworkIncident.id.in_(cases),
        NetworkIncident.alert_count != alert_count,
    )
    fenced = select(SourceSession.id).where(
        SourceSession.tenant_id == tenant,
        SourceSession.id.in_(sources),
        ~source_is_active(
            SourceSession.tenant_id,
            SourceSession.id,
            retained_positive_expiry=retained_positive_expiry,
        ),
    )
    if session.scalar(select(or_(broken_alert.exists(), broken_case.exists(), fenced.exists()))):
        raise _unavailable()


def _unfinalized_sources(session: Session, tenant: UUID, sources: set[UUID]) -> int:
    finalized = (
        select(SourceCompletion.id)
        .join(
            SourceWindowClock,
            and_(
                SourceWindowClock.tenant_id == tenant,
                SourceWindowClock.source_session_id == SourceCompletion.source_session_id,
                SourceWindowClock.completion_id == SourceCompletion.id,
            ),
        )
        .where(
            SourceCompletion.tenant_id == tenant,
            SourceCompletion.source_session_id == SourceSession.id,
            SourceCompletion.sensor_id == SourceSession.sensor_id,
            SourceCompletion.accepted_count == SourceSession.record_count,
            SourceWindowClock.finalized_at.is_not(None),
            SourceWindowClock.watermark_at == SourceCompletion.watermark_at,
            SourceWindowClock.max_observed_at == SourceSession.synthetic_end_at,
        )
        .exists()
    )
    jobs = select(EvaluationJob.id).where(
        EvaluationJob.tenant_id == tenant,
        EvaluationJob.source_session_id == SourceSession.id,
        EvaluationJob.state != "dispatched",
    )
    tasks = select(RuleTask.id).where(
        RuleTask.tenant_id == tenant,
        RuleTask.source_session_id == SourceSession.id,
        RuleTask.state != "done",
    )
    return (
        session.scalar(
            select(func.count())
            .select_from(SourceSession)
            .where(
                SourceSession.tenant_id == tenant,
                SourceSession.id.in_(sources),
                or_(~finalized, jobs.exists(), tasks.exists()),
            )
        )
        or 0
    )


def _verified_sources(
    session: Session, scope: TenantScope, ids: set[UUID], now: datetime, *, lock_work: bool
) -> list[tuple[UUID, UUID, str, datetime]]:
    sources = session.scalars(
        select(SourceSession)
        .where(SourceSession.tenant_id == scope.tenant_id, SourceSession.id.in_(ids))
        .order_by(SourceSession.id)
    ).all()
    if len(sources) != len(ids):
        raise _unavailable()
    result = []
    for source in sources:
        receipt = source_completion(session, source)
        if receipt is not None:
            ready = source_ready_at(session, scope, source, receipt, now, lock_work=lock_work)
            if ready is not None:
                result.append((source.id, receipt.id, receipt.facts_sha256, ready))
    return result


def _verified_retirements(
    session: Session,
    scope: TenantScope,
    markers: list[InvestigationRetirement],
    alerts: set[UUID],
) -> tuple[list[tuple[object, ...]], list[datetime]]:
    tenant = scope.tenant_id
    operation_ids = {marker.operation_id for marker in markers}
    audits = session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.resource_id.in_(operation_ids),
            or_(
                AuditEvent.action == INVESTIGATION_ERASURE_ACTION,
                AuditEvent.resource_type == INVESTIGATION_ERASURE_RESOURCE,
            ),
        )
        .limit(len(operation_ids) + 1)
    ).all()
    approval = {row.resource_id: row for row in audits}
    if len(audits) != len(operation_ids) or approval.keys() != operation_ids:
        raise _unavailable()
    bindings: list[tuple[object, ...]] = []
    try:
        for marker in markers:
            verified = retirement_binding(session, marker, approval[marker.operation_id])
            bindings.append(("retirement", marker.incident_id, *verified))
    except RecoveryBlocked:
        raise _unavailable() from None
    clocks = [server_time(marker.retired_at) for marker in markers]
    for model, ids in (
        (NetworkIncident, {marker.incident_id for marker in markers}),
        (NetworkAlert, alerts),
    ):
        updated = session.execute(
            select(model.id, model.updated_at)
            .where(model.tenant_id == tenant, model.id.in_(ids))
            .order_by(model.id)
        ).all()
        if len(updated) != len(ids):
            raise _unavailable()
        for identifier, timestamp in updated:
            clock = server_time(timestamp)
            bindings.append((model.__tablename__, identifier, clock))
            clocks.append(clock)
    return bindings, clocks


def _component_sha256(
    session: Session,
    tenant: UUID,
    version: int,
    days: int,
    sources: list[tuple[UUID, UUID, str, datetime]],
    alerts: set[UUID],
    retirements: list[tuple[object, ...]],
) -> str:
    digest = sha256()

    def add(fields: tuple[object, ...]) -> None:
        digest.update(json.dumps(fields, separators=(",", ":"), default=str).encode("ascii"))
        digest.update(b"\n")

    # The selected source and evaluation time do not change the connected component.
    add(("positive-evidence-review-v1", tenant, version, days))
    for source in sources:
        add(("source", *source))
    for entry in retirements:
        add(entry)

    batch = IngestBatch
    receipts = (
        select(
            batch.source_session_id,
            batch.id,
            batch.request_hash,
            batch.input_count,
            batch.received_at,
        )
        .where(
            batch.tenant_id == tenant, batch.source_session_id.in_(source[0] for source in sources)
        )
        .order_by(batch.source_session_id, batch.id)
    )
    with session.execute(receipts.execution_options(yield_per=100)) as rows:
        for source_id, batch_id, request_hash, count, received_at in rows:
            add(("receipt", source_id, batch_id, request_hash, count, server_time(received_at)))

    match, evaluation, event = AlertMatch, RuleEvaluation, NetworkEvent
    matches = (
        select(match.alert_id, evaluation.id, event.source_session_id, event.id, evaluation.reason)
        .join(
            evaluation, and_(evaluation.tenant_id == tenant, evaluation.id == match.evaluation_id)
        )
        .join(event, and_(event.tenant_id == tenant, event.id == evaluation.event_id))
        .where(match.tenant_id == tenant, match.alert_id.in_(alerts))
        .order_by(match.alert_id, evaluation.id)
    )
    with session.execute(matches.execution_options(yield_per=100)) as match_rows:
        for entry in match_rows:
            add(("match", *entry))
    return digest.hexdigest()


@dataclass(frozen=True)
class ReviewedComponent:
    view: PositiveEvidenceReview
    source_completions: tuple[tuple[UUID, UUID], ...]
    alerts: frozenset[UUID]
    cases: frozenset[UUID]


def review(
    session: Session, scope: TenantScope, source_id: UUID, now: datetime
) -> PositiveEvidenceReview:
    return assess(session, scope, source_id, now).view


def assess(
    session: Session, scope: TenantScope, source_id: UUID, now: datetime, *, lock_work: bool = False
) -> ReviewedComponent:
    tenant = scope.tenant_id
    if session.get(PositiveEvidenceExpirySource, (tenant, source_id)) is not None:
        raise ApiError(409, "already_expired", "Positive evidence was already approved for expiry")
    nodes = _dependencies(session, tenant, source_id)
    sources, alerts, cases = nodes["source"], nodes["alert"], nodes["network"]
    _validate_memberships(session, tenant, sources, alerts, cases)
    manual = set(
        session.scalars(
            select(ManualIncidentAlert.case_id)
            .where(
                ManualIncidentAlert.tenant_id == tenant,
                ManualIncidentAlert.kind == "network",
                ManualIncidentAlert.alert_id.in_(alerts),
            )
            .distinct()
            .limit(POSITIVE_REVIEW_LIMIT + 1)
        )
    )
    if len(sources) + len(alerts) + len(cases) + len(manual) > POSITIVE_REVIEW_LIMIT:
        raise ApiError(
            503, "retention_evidence_scope_limit", "Positive evidence review scope is too large"
        )
    retirements = list(
        session.scalars(
            select(InvestigationRetirement)
            .where(
                InvestigationRetirement.tenant_id == tenant,
                InvestigationRetirement.kind == "network",
                InvestigationRetirement.incident_id.in_(cases),
            )
            .order_by(InvestigationRetirement.incident_id)
        )
    )
    holds = InvestigationHoldRevision
    latest = session.execute(
        select(holds.kind, holds.held)
        .where(
            holds.tenant_id == tenant,
            or_(
                and_(holds.kind == "network", holds.incident_id.in_(cases)),
                and_(holds.kind == "manual", holds.incident_id.in_(manual)),
            ),
        )
        .ext(distinct_on(holds.kind, holds.incident_id))
        .order_by(holds.kind, holds.incident_id, holds.version.desc())
    )
    held_cases = list(latest)
    held_network = sum(held and kind == "network" for kind, held in held_cases)
    held_manual = sum(held and kind == "manual" for kind, held in held_cases)
    unretired = len(cases) - len(retirements)
    unfinished = _unfinalized_sources(session, tenant, sources)
    now = server_time(now)
    policy = current_policy(session, scope)
    days = policy.positive_evidence_days if policy is not None else None
    version = policy.version if policy is not None else 0
    if days is not None and policy is not None and server_time(policy.approved_at) > now:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")

    status: PositiveTimingStatus
    basis, deadline, component_sha256 = None, None, None
    verified_sources: list[tuple[UUID, UUID, str, datetime]] = []
    if not alerts:
        status = "no_positive_evidence"
    elif days is None:
        status = "policy_disabled"
    elif held_network or held_manual:
        status = "held"
    elif unretired or manual:
        status = "investigation_pending"
    else:
        verified_sources = _verified_sources(session, scope, sources, now, lock_work=lock_work)
        unfinished = len(sources) - len(verified_sources)
        if unfinished:
            status = "source_work_incomplete"
        else:
            if not verify_chain(session, scope).valid:
                raise _unavailable()
            bindings, clocks = _verified_retirements(session, scope, retirements, alerts)
            clocks.extend(source[3] for source in verified_sources)
            basis = max(clocks)
            if basis > now:
                raise ApiError(503, "clock_not_ready", "Server clock is not ready")
            try:
                deadline = basis + timedelta(days=days)
            except OverflowError:
                raise ApiError(503, "clock_not_ready", "Server clock is not ready") from None
            component_sha256 = _component_sha256(
                session, tenant, version, days, verified_sources, alerts, bindings
            )
            status = "age_reached" if now >= deadline else "age_not_reached"
    view = PositiveEvidenceReview(
        tenant_id=tenant,
        source_session_id=source_id,
        source_count=len(sources),
        alert_count=len(alerts),
        network_investigation_count=len(cases),
        unretired_network_count=unretired,
        attached_manual_count=len(manual),
        held_network_count=held_network,
        held_manual_count=held_manual,
        unfinalized_source_count=unfinished,
        timing=PositiveEvidenceTiming(
            status=status,
            policy_version=version,
            retention_days=days,
            age_basis_at=basis,
            eligible_at=deadline,
            component_sha256=component_sha256,
        ),
    )
    return ReviewedComponent(
        view,
        tuple((source, completion) for source, completion, _, _ in verified_sources),
        frozenset(alerts),
        frozenset(cases),
    )


def verify_retained_component(
    session: Session,
    approval: PositiveEvidenceExpiry,
    source_completions: tuple[tuple[UUID, UUID], ...],
    cases: set[UUID],
    alerts: set[UUID],
) -> None:
    """Rebuild the review at the immutable approval clock in a verified audit snapshot."""
    tenant = approval.tenant_id
    scope = TenantScope(tenant)
    sources = {source for source, _ in source_completions}
    if approval.review_source_id is None:
        raise _unavailable()
    nodes = _dependencies(session, tenant, approval.review_source_id)
    if nodes["source"] != sources or nodes["alert"] != alerts or nodes["network"] != cases:
        raise _unavailable()
    _validate_memberships(
        session, tenant, sources, alerts, cases, retained_positive_expiry=approval.id
    )
    manual = select(ManualIncidentAlert.case_id).where(
        ManualIncidentAlert.tenant_id == tenant,
        ManualIncidentAlert.kind == "network",
        ManualIncidentAlert.alert_id.in_(alerts),
    )
    if session.scalar(select(manual.exists())):
        raise _unavailable()
    now = server_time(approval.approved_at)
    verified = _verified_sources(session, scope, sources, now, lock_work=False)
    if {(source, completion) for source, completion, _, _ in verified} != set(source_completions):
        raise _unavailable()
    retirements = list(
        session.scalars(
            select(InvestigationRetirement)
            .where(
                InvestigationRetirement.tenant_id == tenant,
                InvestigationRetirement.kind == "network",
                InvestigationRetirement.incident_id.in_(cases),
            )
            .order_by(InvestigationRetirement.incident_id)
            .limit(len(cases) + 1)
        )
    )
    if len(retirements) != len(cases):
        raise _unavailable()
    bindings, clocks = _verified_retirements(session, scope, retirements, alerts)
    clocks.extend(source[3] for source in verified)
    if (
        max(clocks) != approval.age_basis_at
        or _component_sha256(
            session,
            tenant,
            approval.policy_version,
            approval.retention_days,
            verified,
            alerts,
            bindings,
        )
        != approval.component_sha256
    ):
        raise _unavailable()
