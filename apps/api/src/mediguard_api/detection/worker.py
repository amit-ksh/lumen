import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from ipaddress import IPv4Address, IPv6Address
from typing import Literal, cast
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Uuid, and_, bindparam, case, false, func, or_, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import Update
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.selectable import Select

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.baselines.models import (
    BaselinePeer,
    BaselineRevision,
    BaselineService,
    BaselineState,
)
from mediguard_api.baselines.service import snapshot_view
from mediguard_api.db import transaction
from mediguard_api.detection import sensor_gaps, windows
from mediguard_api.detection.gap_models import HeartbeatGapJob, SensorGapTimer
from mediguard_api.detection.models import (
    AlertMatch,
    IncidentAlert,
    NetworkAlert,
    NetworkIncident,
    RuleDefinition,
    RuleEvaluation,
    RuleTask,
)
from mediguard_api.detection.rules import (
    CATALOG,
    DEFAULT_EVENT_RULES,
    SUPPORTED,
    Observation,
    Service,
    evaluate,
    spec_digest,
)
from mediguard_api.ingestion.models import EvaluationJob, NetworkEvent
from mediguard_api.investigations.registry import register as register_investigation
from mediguard_api.retention.guards import source_is_active
from mediguard_api.tenancy.repository import TenantScope

type QueueName = Literal["dispatch", "rule", "sensor_heartbeat", "sensor_timer"]
type QueueRow = EvaluationJob | RuleTask | HeartbeatGapJob | SensorGapTimer
type QueueModel = (
    type[EvaluationJob] | type[RuleTask] | type[HeartbeatGapJob] | type[SensorGapTimer]
)


KEY_ONLY_RULES = ("NET-001", "NET-002", "NET-004")


def queue_model(queue: QueueName) -> QueueModel:
    models: dict[QueueName, QueueModel] = {
        "dispatch": EvaluationJob,
        "rule": RuleTask,
        "sensor_heartbeat": HeartbeatGapJob,
        "sensor_timer": SensorGapTimer,
    }
    return models[queue]


class LeaseLost(Exception):
    pass


@dataclass(frozen=True)
class Lease:
    scope: TenantScope
    id: UUID
    token: UUID
    queue: QueueName


def claim(
    engine: Engine, scope: TenantScope, queue: QueueName, now: datetime
) -> Lease | Literal["attempts_exhausted"] | None:
    with transaction(engine) as session:
        return _claim(session, scope, queue, now)


# Cache SQL structure only; every scope, time and opaque token is bound afresh.
@lru_cache(maxsize=4)
def _candidate_statement(queue: QueueName) -> Select[UUID, int]:
    model = queue_model(queue)
    tenant = bindparam("claim_tenant_id", type_=Uuid())
    now = bindparam("claim_now", type_=DateTime(timezone=True))
    statement = select(model.id, model.attempts).where(
        model.tenant_id == tenant,
        or_(
            and_(model.state == "pending", model.available_at <= now),
            and_(model.state == "leased", model.lease_until <= now),
        ),
    )
    if model is EvaluationJob or model is RuleTask:
        statement = statement.where(source_is_active(model.tenant_id, model.source_session_id))
    if model is RuleTask:
        statement = statement.where(
            windows.claimable_rules(),
            RuleTask.rule_id.in_(SUPPORTED),
            RuleTask.rule_version == 1,
        )
    return statement.order_by(model.available_at, model.created_at, model.id).limit(1)


@lru_cache(maxsize=4)
def _claim_statement(queue: QueueName) -> Update:
    model = queue_model(queue)
    tenant = bindparam("claim_tenant_id", type_=Uuid())
    candidate = (
        _candidate_statement(queue)
        .with_for_update(skip_locked=True)
        .cte("claim_candidate")
        .prefix_with("MATERIALIZED")
    )
    exhausted = candidate.c.attempts >= 10
    return (
        update(model)
        .where(model.tenant_id == tenant, model.id == candidate.c.id)
        .values(
            state=case((exhausted, "failed"), else_="leased"),
            attempts=case((exhausted, candidate.c.attempts), else_=candidate.c.attempts + 1),
            lease_token=case((exhausted, None), else_=bindparam("claim_token", type_=Uuid())),
            lease_until=case(
                (exhausted, None),
                else_=bindparam("claim_until", type_=DateTime(timezone=True)),
            ),
            error_code=case((exhausted, "lease_attempts_exhausted"), else_=model.error_code),
        )
        .returning(model.id, model.state)
        .execution_options(synchronize_session=False)
    )


@lru_cache(maxsize=1)
def _available_statement() -> Select[bool, bool, bool, bool]:
    return select(
        _candidate_statement("rule").exists().label("rule"),
        _candidate_statement("dispatch").exists().label("dispatch"),
        _candidate_statement("sensor_heartbeat").exists().label("sensor_heartbeat"),
        _candidate_statement("sensor_timer").exists().label("sensor_timer"),
    )


def _claim(
    session: Session, scope: TenantScope, queue: QueueName, now: datetime
) -> Lease | Literal["attempts_exhausted"] | None:
    token = uuid4()
    row = session.execute(
        _claim_statement(queue),
        {
            "claim_tenant_id": scope.tenant_id,
            "claim_now": now,
            "claim_token": token,
            "claim_until": now + timedelta(seconds=30),
        },
    ).one_or_none()
    if row is None:
        return None
    if row.state == "failed":
        return "attempts_exhausted"
    return Lease(scope, row.id, token, queue)


def leased(session: Session, lease: Lease, now: datetime) -> QueueRow:
    model = queue_model(lease.queue)
    statement = select(model).where(model.tenant_id == lease.scope.tenant_id, model.id == lease.id)
    if model is EvaluationJob or model is RuleTask:
        statement = statement.where(source_is_active(model.tenant_id, model.source_session_id))
    row = cast(QueueRow | None, session.scalar(statement.with_for_update()))
    if (
        row is None
        or row.state != "leased"
        or row.lease_token != lease.token
        or row.lease_until is None
        or now >= row.lease_until
    ):
        raise LeaseLost
    return row


def definition(session: Session, rule_id: str, version: int) -> RuleDefinition:
    row = session.scalar(
        select(RuleDefinition).where(
            RuleDefinition.rule_id == rule_id, RuleDefinition.version == version
        )
    )
    return _validated_definition(row, rule_id, version)


def _validated_definition(row: RuleDefinition | None, rule_id: str, version: int) -> RuleDefinition:
    expected = next(
        (spec for spec in CATALOG if spec["rule_id"] == rule_id and spec["version"] == version),
        None,
    )
    if (
        expected is None
        or row is None
        or row.spec_sha256 != spec_digest(expected)
        or hashlib.sha256(row.spec_json.encode()).hexdigest() != row.spec_sha256
    ):
        raise ValueError("rule_spec_unavailable")
    return row


def volume_configured() -> ColumnElement[bool]:
    return (
        select(BaselineRevision.id)
        .where(
            BaselineRevision.tenant_id == NetworkEvent.tenant_id,
            BaselineRevision.id == NetworkEvent.baseline_revision_id,
            BaselineRevision.connection_byte_limit.is_not(None),
        )
        .correlate_except(BaselineRevision)
        .exists()
    )


def dispatch(session: Session, scope: TenantScope, row: EvaluationJob, now: datetime) -> None:
    event_job = row.kind == "event_ingested"
    configured = (
        select(volume_configured())
        .where(
            NetworkEvent.tenant_id == scope.tenant_id,
            NetworkEvent.source_session_id == row.source_session_id,
            NetworkEvent.id == row.event_id,
        )
        .scalar_subquery()
        if event_job
        else false()
    )
    catalog = session.execute(
        select(RuleDefinition, configured).where(
            RuleDefinition.rule_id.in_(SUPPORTED if event_job else ("NET-003",)),
            RuleDefinition.version == 1,
        )
    ).all()
    rule_ids = DEFAULT_EVENT_RULES if event_job else ("NET-003",)
    if event_job and any(enabled for _, enabled in catalog):
        rule_ids = (*rule_ids, "NET-004")
    definitions = {spec.rule_id: spec for spec, _ in catalog}
    existing = set(
        session.scalars(
            select(RuleTask.rule_id).where(
                RuleTask.tenant_id == scope.tenant_id,
                RuleTask.parent_job_id == row.id,
                RuleTask.rule_id.in_(rule_ids),
                RuleTask.rule_version == 1,
            )
        )
    )
    for rule_id in rule_ids:
        spec = _validated_definition(definitions.get(rule_id), rule_id, 1)
        if rule_id not in existing:
            session.add(
                RuleTask(
                    tenant_id=scope.tenant_id,
                    parent_job_id=row.id,
                    source_session_id=row.source_session_id,
                    event_id=row.event_id,
                    completion_id=row.completion_id,
                    rule_id=rule_id,
                    rule_version=1,
                    spec_sha256=spec.spec_sha256,
                    kind="event" if row.kind == "event_ingested" else "finalize_source",
                    state="pending",
                    created_at=now,
                    available_at=now,
                )
            )


def bucket(at: datetime) -> datetime:
    at = at.astimezone(UTC)
    return at.replace(minute=at.minute - at.minute % 5, second=0, microsecond=0)


def consequence(
    session: Session, scope: TenantScope, event: NetworkEvent, result: RuleEvaluation, now: datetime
) -> None:
    assert event.device_id is not None
    previous = session.scalar(
        select(AlertMatch).where(
            AlertMatch.tenant_id == scope.tenant_id,
            AlertMatch.evaluation_id == result.id,
        )
    )
    if previous is not None:
        return
    start = bucket(event.observed_at)
    key = [
        NetworkAlert.tenant_id == scope.tenant_id,
        NetworkAlert.device_id == event.device_id,
        NetworkAlert.responder_ip == event.responder_ip,
        NetworkAlert.responder_port == event.responder_port,
        NetworkAlert.transport == event.transport,
        NetworkAlert.bucket_at == start,
        NetworkAlert.evidence_expiry_id.is_(None),
        NetworkAlert.rule_id == result.rule_id,
        NetworkAlert.rule_version == result.rule_version,
    ]
    alert = session.scalar(select(NetworkAlert).where(*key))
    if alert is None:
        alert = NetworkAlert(
            tenant_id=scope.tenant_id,
            device_id=event.device_id,
            responder_ip=event.responder_ip,
            responder_port=event.responder_port,
            transport=event.transport,
            rule_id=result.rule_id,
            rule_version=result.rule_version,
            spec_sha256=result.spec_sha256,
            bucket_at=start,
            severity="medium",
            evidence_confidence="high",
            identity_confidence="high",
            title={
                "NET-001": "Peer outside approved baseline",
                "NET-002": "Port or transport outside approved baseline",
                "NET-003": "Repeated connection failures",
                "NET-004": "Recorded connection volume exceeded approved limit",
            }[result.rule_id],
            description=(
                "A deterministic network predicate matched metadata. "
                "Human investigation is required; this is not proof of compromise."
            ),
            match_count=1,
            first_seen_at=event.observed_at,
            last_seen_at=event.observed_at,
            created_at=now,
            updated_at=now,
        )
        session.add(alert)
        session.flush()
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            action="alert.created",
            resource_type="alert",
            resource_id=alert.id,
            request_id=uuid4(),
            metadata=AuditMetadata(reason_code="deterministic_rule"),
        )
    session.add(
        AlertMatch(
            tenant_id=scope.tenant_id,
            alert_id=alert.id,
            evaluation_id=result.id,
            device_id=event.device_id,
            rule_id=result.rule_id,
            rule_version=result.rule_version,
            evaluation_outcome="matched",
        )
    )
    session.flush()
    alert.match_count = (
        session.scalar(
            select(func.count())
            .select_from(AlertMatch)
            .where(AlertMatch.tenant_id == scope.tenant_id, AlertMatch.alert_id == alert.id)
        )
        or 0
    )
    alert.first_seen_at = min(alert.first_seen_at, event.observed_at)
    alert.last_seen_at = max(alert.last_seen_at, event.observed_at)
    alert.updated_at = now
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="system"),
        action="alert.evidence_added",
        resource_type="alert",
        resource_id=alert.id,
        request_id=uuid4(),
        metadata=AuditMetadata(reason_code="deterministic_rule"),
    )
    incident = session.scalar(
        select(NetworkIncident).where(
            NetworkIncident.tenant_id == scope.tenant_id,
            NetworkIncident.device_id == event.device_id,
            NetworkIncident.responder_ip == event.responder_ip,
            NetworkIncident.responder_port == event.responder_port,
            NetworkIncident.transport == event.transport,
            NetworkIncident.bucket_at == start,
            NetworkIncident.evidence_expiry_id.is_(None),
        )
    )
    if incident is None:
        incident = NetworkIncident(
            tenant_id=scope.tenant_id,
            device_id=event.device_id,
            responder_ip=event.responder_ip,
            responder_port=event.responder_port,
            transport=event.transport,
            bucket_at=start,
            status="open",
            severity_max="medium",
            alert_count=1,
            version=1,
            title="Network observations",
            summary=(
                "Deterministic network predicates matched metadata. "
                "Human investigation is required."
            ),
            first_seen_at=event.observed_at,
            last_seen_at=event.observed_at,
            created_at=now,
            updated_at=now,
        )
        session.add(incident)
        session.flush()
        register_investigation(session, "network", incident, now)
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            action="incident.created",
            resource_type="incident",
            resource_id=incident.id,
            request_id=uuid4(),
            metadata=AuditMetadata(reason_code="deterministic_rule"),
        )
    member = session.scalar(
        select(IncidentAlert).where(
            IncidentAlert.tenant_id == scope.tenant_id,
            IncidentAlert.incident_id == incident.id,
            IncidentAlert.alert_id == alert.id,
        )
    )
    if member is None:
        session.add(
            IncidentAlert(
                tenant_id=scope.tenant_id,
                incident_id=incident.id,
                alert_id=alert.id,
                device_id=event.device_id,
            )
        )
        session.flush()
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            action="incident.alert_linked",
            resource_type="incident",
            resource_id=incident.id,
            request_id=uuid4(),
            metadata=AuditMetadata(reason_code="deterministic_rule"),
        )
    incident.alert_count = (
        session.scalar(
            select(func.count())
            .select_from(IncidentAlert)
            .where(
                IncidentAlert.tenant_id == scope.tenant_id, IncidentAlert.incident_id == incident.id
            )
        )
        or 0
    )
    incident.first_seen_at = min(incident.first_seen_at, event.observed_at)
    incident.last_seen_at = max(incident.last_seen_at, event.observed_at)
    incident.updated_at = now  # Human status/version/assignment/resolution are untouched.


@lru_cache(maxsize=1)
def _scope_hint_statement() -> Select[
    str, int, str, str, str, str, str, bool, bool, int | None, int | None, int | None
]:
    tenant = bindparam("hint_tenant_id", type_=Uuid())
    peer = (
        select(BaselinePeer.id)
        .where(
            BaselinePeer.tenant_id == tenant,
            BaselinePeer.revision_id == NetworkEvent.baseline_revision_id,
            BaselinePeer.address == NetworkEvent.responder_ip,
        )
        .exists()
    )
    service = (
        select(BaselineService.id)
        .where(
            BaselineService.tenant_id == tenant,
            BaselineService.revision_id == NetworkEvent.baseline_revision_id,
            BaselineService.transport == NetworkEvent.transport,
            BaselineService.port == NetworkEvent.responder_port,
            or_(
                BaselineService.peer_address.is_(None),
                BaselineService.peer_address == NetworkEvent.responder_ip,
            ),
        )
        .exists()
    )
    volume_limit = (
        select(BaselineRevision.connection_byte_limit)
        .where(
            BaselineRevision.tenant_id == tenant,
            BaselineRevision.id == NetworkEvent.baseline_revision_id,
        )
        .scalar_subquery()
    )
    return (
        select(
            RuleTask.rule_id,
            RuleTask.rule_version,
            RuleTask.kind,
            NetworkEvent.identity_status,
            NetworkEvent.identity_method,
            NetworkEvent.identity_confidence,
            NetworkEvent.baseline_reason,
            peer.label("approved_peer"),
            service.label("approved_service"),
            NetworkEvent.origin_bytes,
            NetworkEvent.response_bytes,
            case((RuleTask.rule_id == "NET-004", volume_limit)).label("volume_limit"),
        )
        .join(
            NetworkEvent,
            and_(
                NetworkEvent.tenant_id == tenant,
                NetworkEvent.id == RuleTask.event_id,
                NetworkEvent.source_session_id == RuleTask.source_session_id,
            ),
        )
        .where(RuleTask.tenant_id == tenant, RuleTask.id == bindparam("hint_task_id", type_=Uuid()))
    )


def _exclusive_scope(session: Session, lease: Lease) -> bool:
    if lease.queue == "dispatch":
        return False
    if lease.queue != "rule":
        return True
    # Scalar hints never preload the unlocked lease into the ORM identity map.
    hint = session.execute(
        _scope_hint_statement(),
        {
            "hint_tenant_id": lease.scope.tenant_id,
            "hint_task_id": lease.id,
        },
    ).one_or_none()
    if (
        hint is None
        or hint.rule_version != 1
        or hint.kind != "event"
        or hint.rule_id not in KEY_ONLY_RULES
    ):
        return True
    if (
        hint.identity_status != "resolved"
        or hint.identity_method != "static_ip"
        or hint.identity_confidence != "high"
        or hint.baseline_reason != "active"
    ):
        return False
    if hint.rule_id == "NET-004":
        limit: int | None = hint.volume_limit
        origin: int | None = hint.origin_bytes
        response: int | None = hint.response_bytes
        if limit is None:
            return True
        if origin is None or response is None:
            return False
        # Python integers preserve the exact sum even above the SQL bigint range.
        return origin + response > limit
    return not (hint.approved_peer if hint.rule_id == "NET-001" else hint.approved_service)


def evaluate_task(
    session: Session,
    scope: TenantScope,
    task: RuleTask,
    now: datetime,
    *,
    exclusive: bool = True,
) -> None:
    if not exclusive and (
        task.rule_version != 1 or task.kind != "event" or task.rule_id not in KEY_ONLY_RULES
    ):
        raise ValueError("evaluation_requires_exclusive_scope")
    spec = definition(session, task.rule_id, task.rule_version)
    if (
        spec.spec_sha256 != task.spec_sha256
        or task.rule_id not in SUPPORTED
        or (task.kind != "event" and task.rule_id != "NET-003")
    ):
        raise ValueError("unsupported_rule")
    if task.rule_id == "NET-003":
        if task.kind == "finalize_source":
            windows.finalize_source(session, scope, task, now)
        else:
            windows.event_task(session, scope, task, now, consequence)
        return
    previous = session.scalar(
        select(RuleEvaluation).where(
            RuleEvaluation.tenant_id == scope.tenant_id, RuleEvaluation.task_id == task.id
        )
    )
    if previous is not None:
        if (
            previous.outcome == "matched"
            and session.scalar(
                select(AlertMatch).where(
                    AlertMatch.tenant_id == scope.tenant_id, AlertMatch.evaluation_id == previous.id
                )
            )
            is None
        ):
            raise ValueError("match_evidence_unavailable")
        return
    event = session.scalar(
        select(NetworkEvent).where(
            NetworkEvent.tenant_id == scope.tenant_id,
            NetworkEvent.id == task.event_id,
            NetworkEvent.source_session_id == task.source_session_id,
        )
    )
    if event is None:
        raise ValueError("event_unavailable")
    peers: frozenset[IPv4Address | IPv6Address] = frozenset()
    services: tuple[Service, ...] = ()
    connection_byte_limit = None
    if (
        event.identity_status == "resolved"
        and event.identity_method == "static_ip"
        and event.identity_confidence == "high"
        and event.baseline_reason == "active"
    ):
        revision = session.scalar(
            select(BaselineRevision).where(
                BaselineRevision.tenant_id == scope.tenant_id,
                BaselineRevision.id == event.baseline_revision_id,
            )
        )
        if (
            revision is None
            or revision.state is not BaselineState.ACTIVE
            or revision.effective_from > event.observed_at
            or (
                revision.effective_until is not None
                and event.observed_at >= revision.effective_until
            )
        ):
            raise ValueError("baseline_snapshot_unavailable")
        connection_byte_limit = revision.connection_byte_limit
        if task.rule_id != "NET-004":
            policy = snapshot_view(session, scope, revision)
            peers = frozenset(peer.address for peer in policy.peers)
            services = tuple(
                Service(item.peer_address, str(item.transport), item.port)
                for item in policy.services
            )
    decision = evaluate(
        task.rule_id,
        Observation(
            event.identity_status,
            event.identity_method,
            event.identity_confidence,
            event.baseline_reason,
            event.responder_ip,
            event.responder_port,
            event.transport,
            event.origin_bytes,
            event.response_bytes,
        ),
        peers,
        services,
        connection_byte_limit,
    )
    if decision.outcome == "matched" and not exclusive:
        raise ValueError("evaluation_requires_exclusive_scope")
    result = RuleEvaluation(
        tenant_id=scope.tenant_id,
        task_id=task.id,
        event_id=event.id,
        device_id=event.device_id,
        rule_id=task.rule_id,
        rule_version=task.rule_version,
        spec_sha256=task.spec_sha256,
        outcome=decision.outcome,
        reason=decision.reason,
        evaluated_at=now,
    )
    session.add(result)
    session.flush()
    if decision.outcome == "matched":
        consequence(session, scope, event, result, now)


def complete(engine: Engine, lease: Lease, clock: Callable[[], datetime]) -> bool:
    with transaction(engine) as session:
        exclusive = _exclusive_scope(session, lease)
        lock_tenant(session, lease.scope, write=exclusive, key_only=not exclusive)
        started = clock()
        row = leased(session, lease, started)
        if isinstance(row, EvaluationJob):
            dispatch(session, lease.scope, row, started)
        elif isinstance(row, RuleTask):
            evaluate_task(session, lease.scope, row, started, exclusive=exclusive)
        else:
            spec = definition(session, row.rule_id, row.rule_version)
            if row.spec_sha256 != spec.spec_sha256:
                raise ValueError("rule_spec_unavailable")
            if isinstance(row, HeartbeatGapJob):
                sensor_gaps.evaluate_heartbeat(session, lease.scope, row, started)
            else:
                sensor_gaps.evaluate_timer(session, lease.scope, row, started)
        finished = clock()
        if row.lease_until is None or finished >= row.lease_until or finished < started:
            raise LeaseLost
        row.state = "dispatched" if isinstance(row, EvaluationJob) else "done"
        row.finished_at, row.lease_token, row.lease_until = finished, None, None
        row.error_code = None
    return True


def fail(engine: Engine, lease: Lease, now: datetime) -> str:
    try:
        with transaction(engine) as session:
            lock_tenant(session, lease.scope, write=True)
            row = leased(session, lease, now)
            row.state = "failed" if row.attempts >= 10 else "pending"
            row.error_code = "evaluation_failed"
            row.available_at = now + timedelta(seconds=min(300, 2**row.attempts))
            row.lease_token = row.lease_until = None
        return "failed" if row.state == "failed" else "retry_scheduled"
    except LeaseLost:
        return "lease_lost"


def run_one(
    engine: Engine, scope: TenantScope, clock: Callable[[], datetime], *, queue_offset: int = 0
) -> str:
    queues: tuple[QueueName, ...] = ("rule", "dispatch", "sensor_heartbeat", "sensor_timer")
    if not 0 <= queue_offset < len(queues):
        raise ValueError("queue_offset")
    lease = None
    # Commit the rotated scan's lease before the separate fenced consequence transaction.
    with transaction(engine) as session:
        available = session.execute(
            _available_statement(),
            {"claim_tenant_id": scope.tenant_id, "claim_now": clock()},
        ).one()
        for queue in queues[queue_offset:] + queues[:queue_offset]:
            if not available._mapping[queue]:
                continue
            lease = _claim(session, scope, queue, clock())
            if lease is not None:
                break
    if lease is None:
        return "idle"
    if lease == "attempts_exhausted":
        return lease
    try:
        complete(engine, lease, clock)
        return "dispatched" if lease.queue == "dispatch" else "evaluated"
    except LeaseLost:
        return "lease_lost"
    except Exception:
        return fail(engine, lease, clock())
