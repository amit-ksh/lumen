"""Bounded source eligibility; callers must serialize and recompute before fencing."""

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mediguard_api.detection.models import AlertMatch, RuleEvaluation, RuleTask
from mediguard_api.detection.rules import DEFAULT_EVENT_RULES, SUPPORTED
from mediguard_api.detection.temporal_models import (
    FailureWindowAnchor,
    FailureWindowSnapshot,
    FailureWindowWitness,
    SourceWindowClock,
    WindowAdmission,
)
from mediguard_api.detection.worker import definition, volume_configured
from mediguard_api.errors import ApiError
from mediguard_api.ingestion.models import EvaluationJob, IngestBatch, NetworkEvent
from mediguard_api.retention.models import RetentionPolicyRevision, RetentionRun
from mediguard_api.retention.schemas import EligibilityReason
from mediguard_api.sources.completion import facts_digest
from mediguard_api.sources.models import SourceCompletion, SourceSession
from mediguard_api.tenancy.repository import TenantScope


@dataclass(frozen=True)
class SourceEligibility:
    source_session_id: UUID
    policy_version: int
    reason: EligibilityReason
    completion_id: UUID | None = None
    source_ready_at: datetime | None = None
    eligible_after: datetime | None = None


def current_policy(session: Session, scope: TenantScope) -> RetentionPolicyRevision | None:
    return session.scalar(
        select(RetentionPolicyRevision)
        .where(RetentionPolicyRevision.tenant_id == scope.tenant_id)
        .order_by(RetentionPolicyRevision.version.desc())
        .limit(1)
    )


def server_time(value: datetime | None) -> datetime:
    try:
        if value is not None and value.tzinfo is not None and value.utcoffset() is not None:
            return value.astimezone(UTC)
    except (ValueError, OverflowError):
        pass
    raise ApiError(503, "clock_not_ready", "Server clock is not ready")


def has_evidence_pin(session: Session, scope: TenantScope, source_id: UUID) -> bool:
    events = select(NetworkEvent.id).where(
        NetworkEvent.tenant_id == scope.tenant_id, NetworkEvent.source_session_id == source_id
    )
    evaluations = select(RuleEvaluation.id).where(
        RuleEvaluation.tenant_id == scope.tenant_id, RuleEvaluation.event_id.in_(events)
    )
    queries = [
        evaluations.where(RuleEvaluation.outcome == "matched"),
        select(AlertMatch.evaluation_id).where(
            AlertMatch.tenant_id == scope.tenant_id, AlertMatch.evaluation_id.in_(evaluations)
        ),
        select(FailureWindowSnapshot.id).where(
            FailureWindowSnapshot.tenant_id == scope.tenant_id,
            FailureWindowSnapshot.source_session_id == source_id,
        ),
        select(FailureWindowWitness.snapshot_id).where(
            FailureWindowWitness.tenant_id == scope.tenant_id,
            FailureWindowWitness.source_session_id == source_id,
        ),
        select(FailureWindowAnchor.event_id).where(
            FailureWindowAnchor.tenant_id == scope.tenant_id,
            FailureWindowAnchor.source_session_id == source_id,
            FailureWindowAnchor.qualifying_count >= 5,
        ),
    ]
    return any(session.scalar(select(query.exists())) for query in queries)


def source_eligibility(
    session: Session, scope: TenantScope, source_id: UUID, now: datetime, *, lock_work: bool = False
) -> SourceEligibility:
    source = session.scalar(
        select(SourceSession).where(
            SourceSession.tenant_id == scope.tenant_id, SourceSession.id == source_id
        )
    )
    if source is None:
        raise ApiError(404, "not_found", "Resource not found")
    now = server_time(now)
    policy = current_policy(session, scope)
    version = policy.version if policy is not None else 0
    if (
        session.scalar(
            select(RetentionRun.id).where(
                RetentionRun.tenant_id == scope.tenant_id,
                RetentionRun.source_session_id == source_id,
            )
        )
        is not None
    ):
        return SourceEligibility(source_id, version, "already_expired")
    if policy is None or policy.completed_source_days is None:
        return SourceEligibility(source_id, version, "disabled")
    if server_time(policy.approved_at) > now:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    completion = source_completion(session, source)
    if completion is None:
        return SourceEligibility(source_id, version, "source_incomplete")
    if has_evidence_pin(session, scope, source_id):
        return SourceEligibility(source_id, version, "evidence_pinned", completion.id)
    ready_at = source_ready_at(session, scope, source, completion, now, lock_work=lock_work)
    if ready_at is None:
        return SourceEligibility(source_id, version, "work_incomplete", completion.id)
    try:
        eligible_after = ready_at + timedelta(days=policy.completed_source_days)
    except OverflowError:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready") from None
    return SourceEligibility(
        source_id,
        version,
        "eligible" if now >= eligible_after else "too_recent",
        completion.id,
        ready_at,
        eligible_after,
    )


def source_completion(session: Session, source: SourceSession) -> SourceCompletion | None:
    return session.scalar(
        select(SourceCompletion).where(
            SourceCompletion.tenant_id == source.tenant_id,
            SourceCompletion.sensor_id == source.sensor_id,
            SourceCompletion.source_session_id == source.id,
        )
    )


def source_ready_at(
    session: Session,
    scope: TenantScope,
    source: SourceSession,
    completion: SourceCompletion,
    now: datetime,
    *,
    lock_work: bool = False,
) -> datetime | None:
    """Certify source work and its latest server clock independently of retention authority."""
    source_id = source.id
    if source.tenant_id != scope.tenant_id or (
        completion.tenant_id,
        completion.sensor_id,
        completion.source_session_id,
    ) != (scope.tenant_id, source.sensor_id, source_id):
        raise ApiError(
            503, "retention_source_unavailable", "Source retention evidence is unavailable"
        )
    clock = session.scalar(
        select(SourceWindowClock).where(
            SourceWindowClock.tenant_id == scope.tenant_id,
            SourceWindowClock.source_session_id == source_id,
        )
    )
    if clock is None or clock.finalized_at is None:
        return None
    if (
        clock.completion_id != completion.id
        or clock.watermark_at != completion.watermark_at
        or clock.max_observed_at != source.synthetic_end_at
        or completion.accepted_count != source.record_count
    ):
        raise ApiError(
            503, "retention_source_unavailable", "Source retention evidence is unavailable"
        )
    events = session.execute(
        select(
            NetworkEvent.id,
            NetworkEvent.stable_record_key,
            NetworkEvent.record_hash,
            NetworkEvent.observed_at,
            NetworkEvent.received_at,
            NetworkEvent.snapshot_at,
            volume_configured().label("volume_configured"),
        )
        .where(
            NetworkEvent.tenant_id == scope.tenant_id,
            NetworkEvent.sensor_id == source.sensor_id,
            NetworkEvent.source_session_id == source_id,
        )
        .limit(source.record_count + 1)
    ).all()
    if (
        len(events) != source.record_count
        or min(row.observed_at for row in events) != source.synthetic_start_at
        or max(row.observed_at for row in events) != source.synthetic_end_at
        or not hmac.compare_digest(
            completion.facts_sha256,
            facts_digest(source, ((row.stable_record_key, row.record_hash) for row in events)),
        )
    ):
        raise ApiError(
            503, "retention_source_unavailable", "Source retention evidence is unavailable"
        )
    job_query = (
        select(EvaluationJob)
        .where(
            EvaluationJob.tenant_id == scope.tenant_id,
            EvaluationJob.source_session_id == source_id,
        )
        .order_by(EvaluationJob.id)
        .limit(source.record_count + 2)
    )
    if lock_work:
        job_query = job_query.with_for_update().execution_options(populate_existing=True)
    jobs = session.scalars(job_query).all()
    event_jobs = {row.event_id: row.id for row in jobs if row.kind == "event_ingested"}
    completion_jobs = [row for row in jobs if row.kind == "source_completed"]
    if (
        len(jobs) != source.record_count + 1
        or set(event_jobs) != {row.id for row in events}
        or len(completion_jobs) != 1
        or completion_jobs[0].completion_id != completion.id
        or any(row.state != "dispatched" for row in jobs)
    ):
        return None
    try:
        rule_ids = (
            SUPPORTED if any(row.volume_configured for row in events) else DEFAULT_EVENT_RULES
        )
        definitions = [definition(session, rule_id, 1) for rule_id in rule_ids]
    except ValueError:
        raise ApiError(
            503, "retention_source_unavailable", "Source retention evidence is unavailable"
        ) from None
    volume_events = {row.id for row in events if row.volume_configured}
    expected_tasks: set[tuple[UUID, UUID | None, UUID | None, str, int, str, str]] = {
        (job_id, event_id, None, item.rule_id, item.version, item.spec_sha256, "event")
        for event_id, job_id in event_jobs.items()
        for item in definitions
        if item.rule_id != "NET-004" or event_id in volume_events
    }
    final = next(item for item in definitions if item.rule_id == "NET-003")
    expected_tasks.add(
        (
            completion_jobs[0].id,
            None,
            completion.id,
            final.rule_id,
            final.version,
            final.spec_sha256,
            "finalize_source",
        )
    )
    task_query = (
        select(RuleTask)
        .where(RuleTask.tenant_id == scope.tenant_id, RuleTask.source_session_id == source_id)
        .order_by(RuleTask.id)
        .limit(len(expected_tasks) + 1)
    )
    if lock_work:
        task_query = task_query.with_for_update().execution_options(populate_existing=True)
    tasks = session.scalars(task_query).all()
    if (
        len(tasks) != len(expected_tasks)
        or {
            (
                row.parent_job_id,
                row.event_id,
                row.completion_id,
                row.rule_id,
                row.rule_version,
                row.spec_sha256,
                row.kind,
            )
            for row in tasks
        }
        != expected_tasks
        or any(row.state != "done" for row in tasks)
    ):
        return None
    evaluations = session.scalars(
        select(RuleEvaluation)
        .join(
            RuleTask,
            (RuleTask.tenant_id == RuleEvaluation.tenant_id)
            & (RuleTask.id == RuleEvaluation.task_id),
        )
        .where(
            RuleEvaluation.tenant_id == scope.tenant_id,
            RuleTask.tenant_id == scope.tenant_id,
            RuleTask.source_session_id == source_id,
        )
        .limit(source.record_count * len(SUPPORTED) + 1)
    ).all()
    expected_evaluations = {
        (row.id, row.event_id, row.rule_id, row.rule_version, row.spec_sha256)
        for row in tasks
        if row.kind == "event"
    }
    if (
        len(evaluations) != len(expected_evaluations)
        or {
            (row.task_id, row.event_id, row.rule_id, row.rule_version, row.spec_sha256)
            for row in evaluations
        }
        != expected_evaluations
    ):
        return None
    admissions = session.scalars(
        select(WindowAdmission)
        .where(
            WindowAdmission.tenant_id == scope.tenant_id,
            WindowAdmission.source_session_id == source_id,
        )
        .limit(source.record_count + 1)
    ).all()
    anchors = session.scalars(
        select(FailureWindowAnchor)
        .where(
            FailureWindowAnchor.tenant_id == scope.tenant_id,
            FailureWindowAnchor.source_session_id == source_id,
        )
        .limit(source.record_count + 1)
    ).all()
    expected_anchors = {
        (row.event_id, row.id, row.outcome == "matched")
        for row in evaluations
        if row.rule_id == "NET-003"
        and row.reason in ("below_failure_threshold", "failure_threshold")
    }
    if (
        len(admissions) != source.record_count
        or {row.event_id for row in admissions} != {row.id for row in events}
        or len(anchors) != len(expected_anchors)
        or {(row.event_id, row.evaluation_id, row.qualifying_count >= 5) for row in anchors}
        != expected_anchors
        or any(row.finalized_at is None for row in anchors)
    ):
        return None
    latest_batch = session.scalar(
        select(IngestBatch.received_at)
        .where(
            IngestBatch.tenant_id == scope.tenant_id,
            IngestBatch.sensor_id == source.sensor_id,
            IngestBatch.source_session_id == source_id,
        )
        .order_by(IngestBatch.received_at.desc())
        .limit(1)
    )
    if latest_batch is None:
        raise ApiError(
            503, "retention_source_unavailable", "Source retention evidence is unavailable"
        )
    clocks = [
        server_time(source.created_at),
        server_time(completion.completed_at),
        server_time(clock.finalized_at),
        server_time(latest_batch),
    ]
    work: list[EvaluationJob | RuleTask] = [*jobs, *tasks]
    for row in work:
        finished = server_time(row.finished_at)
        if finished < max(server_time(row.created_at), server_time(row.available_at)):
            raise ApiError(503, "clock_not_ready", "Server clock is not ready")
        clocks.append(finished)
    clocks.extend(server_time(row.received_at) for row in events)
    clocks.extend(server_time(row.snapshot_at) for row in events)
    clocks.extend(server_time(row.evaluated_at) for row in evaluations)
    clocks.extend(server_time(row.admitted_at) for row in admissions)
    clocks.extend(server_time(row.evaluated_at) for row in anchors)
    clocks.extend(server_time(row.finalized_at) for row in anchors)
    if any(row.qualifying_count >= 5 for row in anchors):
        earliest, latest = session.execute(
            select(
                func.min(FailureWindowSnapshot.recorded_at),
                func.max(FailureWindowSnapshot.recorded_at),
            ).where(
                FailureWindowSnapshot.tenant_id == scope.tenant_id,
                FailureWindowSnapshot.source_session_id == source_id,
            )
        ).one()
        if earliest is None or latest is None:
            raise ApiError(
                503, "retention_source_unavailable", "Source retention evidence is unavailable"
            )
        clocks.extend((server_time(earliest), server_time(latest)))
    if (
        min(clocks) < server_time(source.created_at)
        or max(clocks) > now
        or (server_time(clock.finalized_at) < server_time(completion.completed_at))
    ):
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    return max(clocks)
