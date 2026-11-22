from collections.abc import Callable
from datetime import datetime, timedelta
from functools import lru_cache

from sqlalchemy import Select, and_, exists, func, literal, or_, select, update
from sqlalchemy.orm import Session, aliased
from sqlalchemy.sql.elements import ColumnElement

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.baselines.models import BaselineRevision, BaselineState
from mediguard_api.detection.models import (
    AlertMatch,
    IncidentAlert,
    NetworkAlert,
    NetworkIncident,
    RuleEvaluation,
    RuleTask,
)
from mediguard_api.detection.temporal_models import (
    FailureWindowAnchor,
    FailureWindowSnapshot,
    FailureWindowWitness,
    SourceWindowClock,
    WindowAdmission,
)
from mediguard_api.ingestion.models import EvaluationJob, NetworkEvent
from mediguard_api.sources.models import SourceCompletion, SourceSession
from mediguard_api.tenancy.repository import TenantScope

type Emit = Callable[[Session, TenantScope, NetworkEvent, RuleEvaluation, datetime], None]


def completion_ready_predicate() -> ColumnElement[bool]:
    jobs, tasks = aliased(EvaluationJob), aliased(RuleTask)
    return ~exists(
        select(jobs.id).where(
            jobs.tenant_id == RuleTask.tenant_id,
            jobs.source_session_id == RuleTask.source_session_id,
            jobs.kind == "event_ingested",
            jobs.state != "dispatched",
        )
    ) & ~exists(
        select(tasks.id).where(
            tasks.tenant_id == RuleTask.tenant_id,
            tasks.source_session_id == RuleTask.source_session_id,
            tasks.rule_id == "NET-003",
            tasks.rule_version == 1,
            tasks.kind == "event",
            tasks.state != "done",
        )
    )


# Cache SQL structure only; tenant/time values are bound on each claim.
@lru_cache(maxsize=1)
def claimable_rules() -> ColumnElement[bool]:
    return or_(
        RuleTask.kind == "event",
        and_(
            RuleTask.kind == "finalize_source",
            RuleTask.rule_id == "NET-003",
            completion_ready_predicate(),
        ),
    )


def reason_for(event: NetworkEvent, admission: WindowAdmission) -> str | None:
    if event.identity_status != "resolved":
        return "identity_unresolved"
    if event.identity_method != "static_ip" or event.identity_confidence != "high":
        return "identity_not_high"
    if event.baseline_reason != "active":
        return "baseline_not_active"
    if admission.status != "eligible":
        return admission.status
    if event.transport != "tcp":
        return "not_tcp"
    if event.connection_state not in {"S0", "REJ"}:
        return "not_failure"
    return None


def support_query(scope: TenantScope, anchor: NetworkEvent) -> Select[NetworkEvent]:
    return (
        select(NetworkEvent)
        .join(
            WindowAdmission,
            and_(
                WindowAdmission.tenant_id == NetworkEvent.tenant_id,
                WindowAdmission.event_id == NetworkEvent.id,
            ),
        )
        .where(
            NetworkEvent.tenant_id == scope.tenant_id,
            WindowAdmission.tenant_id == scope.tenant_id,
            WindowAdmission.source_session_id == anchor.source_session_id,
            WindowAdmission.status == "eligible",
            NetworkEvent.source_session_id == anchor.source_session_id,
            NetworkEvent.device_id == anchor.device_id,
            NetworkEvent.responder_ip == anchor.responder_ip,
            NetworkEvent.responder_port == anchor.responder_port,
            NetworkEvent.transport == "tcp",
            NetworkEvent.connection_state.in_(("S0", "REJ")),
            NetworkEvent.identity_status == "resolved",
            NetworkEvent.identity_method == "static_ip",
            NetworkEvent.identity_confidence == "high",
            NetworkEvent.baseline_reason == "active",
            NetworkEvent.observed_at > literal(anchor.observed_at) - timedelta(seconds=60),
            NetworkEvent.observed_at <= anchor.observed_at,
        )
    )


def recompute(
    session: Session,
    scope: TenantScope,
    event: NetworkEvent,
    result: RuleEvaluation,
    now: datetime,
    emit: Emit,
) -> None:
    assert event.device_id is not None
    query = support_query(scope, event)
    count = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    if not 1 <= count <= 10_000:
        raise ValueError("window_count_unavailable")
    anchor = session.scalar(
        select(FailureWindowAnchor).where(
            FailureWindowAnchor.tenant_id == scope.tenant_id,
            FailureWindowAnchor.event_id == event.id,
        )
    )
    if result.outcome == "matched":
        if anchor is None:
            raise ValueError("positive_window_evidence_unavailable")
        snapshot = session.scalar(
            select(FailureWindowSnapshot).where(
                FailureWindowSnapshot.tenant_id == scope.tenant_id,
                FailureWindowSnapshot.anchor_event_id == event.id,
                FailureWindowSnapshot.qualifying_count == anchor.qualifying_count,
            )
        )
        historical_witness_ids = (
            []
            if snapshot is None
            else list(
                session.scalars(
                    select(FailureWindowWitness.event_id)
                    .where(
                        FailureWindowWitness.tenant_id == scope.tenant_id,
                        FailureWindowWitness.snapshot_id == snapshot.id,
                    )
                    .order_by(FailureWindowWitness.position)
                    .limit(6)
                )
            )
        )
        match = session.scalar(
            select(AlertMatch).where(
                AlertMatch.tenant_id == scope.tenant_id,
                AlertMatch.evaluation_id == result.id,
            )
        )
        supported = session.scalar(
            select(func.count()).select_from(
                query.where(NetworkEvent.id.in_(historical_witness_ids)).subquery()
            )
        )
        if snapshot is None or len(historical_witness_ids) != 5 or match is None or supported != 5:
            raise ValueError("positive_window_evidence_unavailable")
    if anchor is None:
        anchor = FailureWindowAnchor(
            tenant_id=scope.tenant_id,
            event_id=event.id,
            evaluation_id=result.id,
            source_session_id=event.source_session_id,
            device_id=event.device_id,
            rule_id="NET-003",
            rule_version=1,
            qualifying_count=count,
            evaluated_at=now,
            finalized_at=None,
        )
        session.add(anchor)
    elif count < anchor.qualifying_count:
        raise ValueError("window_evidence_regressed")
    elif anchor.finalized_at is not None:
        if count != anchor.qualifying_count:
            raise ValueError("finalized_window_changed")
        return
    anchor.qualifying_count, anchor.evaluated_at = count, now
    if count < 5:
        result.outcome, result.reason = "not_matched", "below_failure_threshold"
        session.flush()
        return
    result.outcome, result.reason = "matched", "failure_threshold"
    session.flush()
    existing = session.scalar(
        select(FailureWindowSnapshot).where(
            FailureWindowSnapshot.tenant_id == scope.tenant_id,
            FailureWindowSnapshot.anchor_event_id == event.id,
            FailureWindowSnapshot.qualifying_count == count,
        )
    )
    if existing is not None:
        # No duplicate snapshot, consequence or audit on a retry/unchanged count.
        return
    witnesses = list(
        session.scalars(
            query.order_by(
                NetworkEvent.observed_at,
                NetworkEvent.stable_record_key.collate("C"),
                NetworkEvent.id,
            ).limit(5)
        )
    )
    if len(witnesses) != 5:
        raise ValueError("window_witnesses_unavailable")
    previous_match = session.scalar(
        select(AlertMatch).where(
            AlertMatch.tenant_id == scope.tenant_id,
            AlertMatch.evaluation_id == result.id,
        )
    )
    snapshot = FailureWindowSnapshot(
        tenant_id=scope.tenant_id,
        anchor_event_id=event.id,
        evaluation_id=result.id,
        source_session_id=event.source_session_id,
        device_id=event.device_id,
        rule_id="NET-003",
        rule_version=1,
        evaluation_outcome="matched",
        qualifying_count=count,
        recorded_at=now,
    )
    session.add(snapshot)
    session.flush()
    for index, witness in enumerate(witnesses):
        session.add(
            FailureWindowWitness(
                tenant_id=scope.tenant_id,
                snapshot_id=snapshot.id,
                position=index,
                event_id=witness.id,
                source_session_id=event.source_session_id,
                device_id=event.device_id,
            )
        )
    emit(session, scope, event, result, now)
    if previous_match is not None:
        alert = session.scalar(
            select(NetworkAlert).where(
                NetworkAlert.tenant_id == scope.tenant_id,
                NetworkAlert.id == previous_match.alert_id,
            )
        )
        incident = session.scalar(
            select(NetworkIncident)
            .join(
                IncidentAlert,
                and_(
                    IncidentAlert.tenant_id == NetworkIncident.tenant_id,
                    IncidentAlert.incident_id == NetworkIncident.id,
                ),
            )
            .where(
                NetworkIncident.tenant_id == scope.tenant_id,
                IncidentAlert.tenant_id == scope.tenant_id,
                IncidentAlert.alert_id == previous_match.alert_id,
            )
        )
        if alert is None or incident is None:
            raise ValueError("match_incident_unavailable")
        # Additional witnesses can change an existing positive window without
        # introducing a new match in this grouping bucket.
        alert.updated_at = incident.updated_at = now
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            action="alert.evidence_added",
            resource_type="alert",
            resource_id=previous_match.alert_id,
            request_id=snapshot.id,
            metadata=AuditMetadata(reason_code="deterministic_rule"),
        )


def event_task(
    session: Session,
    scope: TenantScope,
    task: RuleTask,
    now: datetime,
    emit: Emit,
) -> None:
    context = session.execute(
        select(NetworkEvent, WindowAdmission, RuleEvaluation)
        .select_from(NetworkEvent)
        .outerjoin(
            WindowAdmission,
            and_(
                WindowAdmission.tenant_id == NetworkEvent.tenant_id,
                WindowAdmission.source_session_id == NetworkEvent.source_session_id,
                WindowAdmission.event_id == NetworkEvent.id,
            ),
        )
        .outerjoin(
            RuleEvaluation,
            and_(
                RuleEvaluation.tenant_id == NetworkEvent.tenant_id,
                RuleEvaluation.task_id == task.id,
            ),
        )
        .where(
            NetworkEvent.tenant_id == scope.tenant_id,
            NetworkEvent.source_session_id == task.source_session_id,
            NetworkEvent.id == task.event_id,
        )
    ).one_or_none()
    if context is None:
        raise ValueError("event_unavailable")
    event, admission, result = context
    if admission is None:
        raise ValueError("window_admission_unavailable")
    reason = reason_for(event, admission)
    if result is None:
        result = RuleEvaluation(
            tenant_id=scope.tenant_id,
            task_id=task.id,
            event_id=event.id,
            device_id=event.device_id,
            rule_id="NET-003",
            rule_version=1,
            spec_sha256=task.spec_sha256,
            outcome="not_applicable" if reason else "not_matched",
            reason=reason or "below_failure_threshold",
            evaluated_at=now,
        )
        session.add(result)
        session.flush()
    if reason is None:
        policy = session.scalar(
            select(BaselineRevision).where(
                BaselineRevision.tenant_id == scope.tenant_id,
                BaselineRevision.id == event.baseline_revision_id,
            )
        )
        if (
            policy is None
            or policy.state is not BaselineState.ACTIVE
            or policy.effective_from > event.observed_at
            or (policy.effective_until is not None and event.observed_at >= policy.effective_until)
        ):
            raise ValueError("baseline_snapshot_unavailable")
        recompute(session, scope, event, result, now, emit)
        neighbors = list(
            session.execute(
                select(FailureWindowAnchor, NetworkEvent, RuleEvaluation)
                .select_from(FailureWindowAnchor)
                .join(
                    NetworkEvent,
                    and_(
                        FailureWindowAnchor.tenant_id == NetworkEvent.tenant_id,
                        FailureWindowAnchor.event_id == NetworkEvent.id,
                    ),
                )
                .join(
                    RuleEvaluation,
                    and_(
                        RuleEvaluation.tenant_id == FailureWindowAnchor.tenant_id,
                        RuleEvaluation.id == FailureWindowAnchor.evaluation_id,
                    ),
                )
                .where(
                    FailureWindowAnchor.tenant_id == scope.tenant_id,
                    NetworkEvent.tenant_id == scope.tenant_id,
                    RuleEvaluation.tenant_id == scope.tenant_id,
                    FailureWindowAnchor.source_session_id == event.source_session_id,
                    FailureWindowAnchor.finalized_at.is_(None),
                    NetworkEvent.device_id == event.device_id,
                    NetworkEvent.responder_ip == event.responder_ip,
                    NetworkEvent.responder_port == event.responder_port,
                    NetworkEvent.transport == event.transport,
                    NetworkEvent.observed_at >= event.observed_at,
                    NetworkEvent.observed_at - literal(event.observed_at) < timedelta(seconds=60),
                    NetworkEvent.id != event.id,
                )
                .order_by(NetworkEvent.observed_at, NetworkEvent.stable_record_key.collate("C"))
                .limit(10_001)
            )
        )
        if len(neighbors) > 10_000:
            raise ValueError("window_anchor_bound")
        for _, neighbor, evaluation in neighbors:
            recompute(session, scope, neighbor, evaluation, now, emit)
    maybe_finalize(session, scope, task, now)


def maybe_finalize(session: Session, scope: TenantScope, task: RuleTask, now: datetime) -> None:
    if (
        session.scalar(
            select(EvaluationJob.id)
            .where(
                EvaluationJob.tenant_id == scope.tenant_id,
                EvaluationJob.source_session_id == task.source_session_id,
                EvaluationJob.kind == "event_ingested",
                EvaluationJob.state != "dispatched",
            )
            .limit(1)
        )
        is not None
    ):
        return
    if (
        session.scalar(
            select(RuleTask.id)
            .where(
                RuleTask.tenant_id == scope.tenant_id,
                RuleTask.source_session_id == task.source_session_id,
                RuleTask.rule_id == "NET-003",
                RuleTask.rule_version == 1,
                RuleTask.kind == "event",
                RuleTask.state != "done",
                RuleTask.id != task.id,
            )
            .limit(1)
        )
        is not None
    ):
        return
    clock = session.scalar(
        select(SourceWindowClock)
        .where(
            SourceWindowClock.tenant_id == scope.tenant_id,
            SourceWindowClock.source_session_id == task.source_session_id,
        )
        .with_for_update()
    )
    if clock is None:
        raise ValueError("window_clock_unavailable")
    cutoff = clock.watermark_at
    if cutoff is not None:
        ids = select(NetworkEvent.id).where(
            NetworkEvent.tenant_id == scope.tenant_id,
            NetworkEvent.source_session_id == task.source_session_id,
            NetworkEvent.observed_at < cutoff,
        )
        session.execute(
            update(FailureWindowAnchor)
            .where(
                FailureWindowAnchor.tenant_id == scope.tenant_id,
                FailureWindowAnchor.source_session_id == task.source_session_id,
                FailureWindowAnchor.finalized_at.is_(None),
                FailureWindowAnchor.event_id.in_(ids),
            )
            .values(finalized_at=now)
        )


def finalize_source(session: Session, scope: TenantScope, task: RuleTask, now: datetime) -> None:
    ready = session.scalar(
        select(RuleTask.id).where(
            RuleTask.tenant_id == scope.tenant_id,
            RuleTask.id == task.id,
            completion_ready_predicate(),
        )
    )
    if ready is None:
        raise ValueError("window_dependencies_unavailable")
    source = session.scalar(
        select(SourceSession).where(
            SourceSession.tenant_id == scope.tenant_id,
            SourceSession.id == task.source_session_id,
        )
    )
    receipt = session.scalar(
        select(SourceCompletion).where(
            SourceCompletion.tenant_id == scope.tenant_id,
            SourceCompletion.source_session_id == task.source_session_id,
            SourceCompletion.id == task.completion_id,
        )
    )
    clock = session.scalar(
        select(SourceWindowClock)
        .where(
            SourceWindowClock.tenant_id == scope.tenant_id,
            SourceWindowClock.source_session_id == task.source_session_id,
        )
        .with_for_update()
    )
    admitted = session.scalar(
        select(func.count())
        .select_from(WindowAdmission)
        .where(
            WindowAdmission.tenant_id == scope.tenant_id,
            WindowAdmission.source_session_id == task.source_session_id,
        )
    )
    evaluated = session.scalar(
        select(func.count())
        .select_from(RuleEvaluation)
        .join(
            RuleTask,
            and_(
                RuleTask.tenant_id == RuleEvaluation.tenant_id,
                RuleTask.id == RuleEvaluation.task_id,
            ),
        )
        .where(
            RuleEvaluation.tenant_id == scope.tenant_id,
            RuleEvaluation.rule_id == "NET-003",
            RuleTask.tenant_id == scope.tenant_id,
            RuleTask.source_session_id == task.source_session_id,
            RuleTask.kind == "event",
            RuleTask.state == "done",
        )
    )
    if (
        source is None
        or receipt is None
        or clock is None
        or admitted != source.record_count
        or evaluated != source.record_count
    ):
        raise ValueError("window_finalization_unavailable")
    if clock.completion_id is not None:
        if clock.completion_id != receipt.id:
            raise ValueError("window_completion_conflict")
        return
    session.execute(
        update(FailureWindowAnchor)
        .where(
            FailureWindowAnchor.tenant_id == scope.tenant_id,
            FailureWindowAnchor.source_session_id == task.source_session_id,
            FailureWindowAnchor.finalized_at.is_(None),
        )
        .values(finalized_at=now)
    )
    clock.completion_id, clock.finalized_at = receipt.id, now
    clock.watermark_at = receipt.watermark_at
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="system"),
        action="source.windows_finalized",
        resource_type="source_session",
        resource_id=source.id,
        request_id=task.id,
        metadata=AuditMetadata(reason_code="deterministic_rule"),
    )
