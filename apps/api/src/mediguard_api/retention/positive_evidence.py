"""Bounded tenant-local dependency review for positive source evidence."""

from collections import defaultdict
from uuid import UUID

from sqlalchemy import and_, func, literal, or_, select, true, tuple_, union_all
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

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
from mediguard_api.ingestion.models import EvaluationJob, NetworkEvent
from mediguard_api.investigations.models import (
    InvestigationHoldRevision,
    InvestigationRetirement,
    ManualIncidentAlert,
)
from mediguard_api.retention.models import RetentionRun
from mediguard_api.retention.schemas import POSITIVE_REVIEW_LIMIT, PositiveEvidenceReview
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
    session: Session, tenant: UUID, sources: set[UUID], alerts: set[UUID], cases: set[UUID]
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
    fenced = select(RetentionRun.id).where(
        RetentionRun.tenant_id == tenant, RetentionRun.source_session_id.in_(sources)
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


def review(session: Session, scope: TenantScope, source_id: UUID) -> PositiveEvidenceReview:
    tenant = scope.tenant_id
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
    retirements = InvestigationRetirement
    retired_count = (
        session.scalar(
            select(func.count())
            .select_from(retirements)
            .where(
                retirements.tenant_id == tenant,
                retirements.kind == "network",
                retirements.incident_id.in_(cases),
            )
        )
        or 0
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
    return PositiveEvidenceReview(
        tenant_id=tenant,
        source_session_id=source_id,
        source_count=len(sources),
        alert_count=len(alerts),
        network_investigation_count=len(cases),
        unretired_network_count=len(cases) - retired_count,
        attached_manual_count=len(manual),
        held_network_count=sum(held and kind == "network" for kind, held in held_cases),
        held_manual_count=sum(held and kind == "manual" for kind, held in held_cases),
        unfinalized_source_count=_unfinalized_sources(session, tenant, sources),
    )
