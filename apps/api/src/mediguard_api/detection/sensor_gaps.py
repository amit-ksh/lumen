from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediguard_api.audit.service import (
    AuditAction,
    AuditActor,
    AuditMetadata,
    ResourceType,
    append_audit,
)
from mediguard_api.detection.gap_models import (
    HeartbeatGapJob,
    SensorGapAlert,
    SensorGapEpisode,
    SensorGapIncident,
    SensorGapTimer,
    SensorVisibilityClock,
)
from mediguard_api.detection.gap_queue import deadline, overdue
from mediguard_api.investigations.registry import register as register_investigation
from mediguard_api.sensors.models import Sensor, SensorHeartbeat
from mediguard_api.tenancy.repository import TenantScope


def checked_sensor(session: Session, scope: TenantScope, sensor_id: UUID, now: datetime) -> Sensor:
    sensor = session.scalar(
        select(Sensor)
        .where(Sensor.tenant_id == scope.tenant_id, Sensor.id == sensor_id)
        .with_for_update()
    )
    if sensor is None:
        raise ValueError("sensor_evidence_unavailable")
    clock = session.scalar(
        select(SensorVisibilityClock)
        .where(
            SensorVisibilityClock.tenant_id == scope.tenant_id,
            SensorVisibilityClock.sensor_id == sensor.id,
        )
        .with_for_update()
    )
    if clock is None:
        raise ValueError("sensor_clock_unavailable")
    if (
        now < sensor.created_at
        or (sensor.last_seen_at is not None and now < sensor.last_seen_at)
        or (clock.evaluated_at is not None and now < clock.evaluated_at)
    ):
        raise ValueError("server_clock_uncertain")
    clock.evaluated_at = now
    return sensor


def heartbeat(
    session: Session, scope: TenantScope, sensor_id: UUID, sequence: int
) -> SensorHeartbeat:
    receipt = session.scalar(
        select(SensorHeartbeat).where(
            SensorHeartbeat.tenant_id == scope.tenant_id,
            SensorHeartbeat.sensor_id == sensor_id,
            SensorHeartbeat.sequence == sequence,
        )
    )
    if receipt is None:
        raise ValueError("heartbeat_evidence_unavailable")
    return receipt


def episode(
    session: Session,
    scope: TenantScope,
    sensor: Sensor,
    basis: SensorHeartbeat | None,
    recovery: SensorHeartbeat | None,
    now: datetime,
    spec_sha256: str,
) -> SensorGapEpisode:
    sequence = basis.sequence if basis is not None else 0
    basis_at = basis.received_at if basis is not None else sensor.created_at
    if not overdue(basis_at, recovery.received_at if recovery is not None else now):
        raise ValueError("gap_predicate_unavailable")
    item = session.scalar(
        select(SensorGapEpisode).where(
            SensorGapEpisode.tenant_id == scope.tenant_id,
            SensorGapEpisode.sensor_id == sensor.id,
            SensorGapEpisode.basis_sequence == sequence,
        )
    )
    if item is None:
        item = SensorGapEpisode(
            tenant_id=scope.tenant_id,
            sensor_id=sensor.id,
            capture_segment_id=sensor.capture_segment_id,
            capture_mode=str(sensor.capture_mode),
            rule_id="SYS-001",
            rule_version=1,
            spec_sha256=spec_sha256,
            enrolled_at=sensor.created_at,
            basis_heartbeat_id=basis.id if basis else None,
            basis_sequence=sequence,
            basis_at=basis_at,
            reason="heartbeat_overdue" if basis else "never_seen_overdue",
            started_at=deadline(basis_at),
            detected_at=now,
            recovery_heartbeat_id=recovery.id if recovery else None,
            recovery_sequence=recovery.sequence if recovery else None,
            recovery_at=recovery.received_at if recovery else None,
        )
        session.add(item)
        session.flush()
        created_alert = SensorGapAlert(
            tenant_id=scope.tenant_id,
            episode_id=item.id,
            severity="low",
            evidence_confidence="high",
            identity_confidence="unknown",
            time_basis="server_time",
            title="Sensor heartbeat gap",
            description=(
                "A server-time heartbeat gap was recorded. This is a visibility signal "
                "requiring human investigation; it does not establish device compromise "
                "or clinical state."
            ),
            created_at=now,
            updated_at=now,
        )
        session.add(created_alert)
        session.flush()
        created_incident = SensorGapIncident(
            tenant_id=scope.tenant_id,
            episode_id=item.id,
            alert_id=created_alert.id,
            status="open",
            severity_max="low",
            title="Sensor visibility investigation",
            summary=(
                "Enrollment and heartbeat timing indicate a sensor visibility gap "
                "requiring human review."
            ),
            version=1,
            first_seen_at=item.started_at,
            last_seen_at=recovery.received_at if recovery else now,
            created_at=now,
            updated_at=now,
        )
        session.add(created_incident)
        session.flush()
        register_investigation(session, "sensor", created_incident, now)
        audit_items: tuple[tuple[AuditAction, ResourceType, UUID], ...] = (
            ("sensor.gap_opened", "sensor_gap_episode", item.id),
            ("alert.created", "alert", created_alert.id),
            ("incident.created", "incident", created_incident.id),
        )
        for action, kind, identity in audit_items:
            append_audit(
                session,
                scope,
                actor=AuditActor(actor_type="system"),
                action=action,
                resource_type=kind,
                resource_id=identity,
                request_id=uuid4(),
                metadata=AuditMetadata(reason_code="deterministic_rule"),
            )
        if recovery is not None:
            append_audit(
                session,
                scope,
                actor=AuditActor(actor_type="system"),
                action="sensor.gap_recovered",
                resource_type="sensor_gap_episode",
                resource_id=item.id,
                request_id=recovery.id,
                metadata=AuditMetadata(reason_code="deterministic_rule"),
            )
        return item
    if (
        item.spec_sha256 != spec_sha256
        or item.basis_at != basis_at
        or item.enrolled_at != sensor.created_at
    ):
        raise ValueError("gap_evidence_unavailable")
    alert = session.scalar(
        select(SensorGapAlert).where(
            SensorGapAlert.tenant_id == scope.tenant_id, SensorGapAlert.episode_id == item.id
        )
    )
    incident = session.scalar(
        select(SensorGapIncident).where(
            SensorGapIncident.tenant_id == scope.tenant_id, SensorGapIncident.episode_id == item.id
        )
    )
    if alert is None or incident is None or incident.alert_id != alert.id:
        raise ValueError("gap_evidence_unavailable")
    if recovery is not None:
        if item.recovery_heartbeat_id is not None:
            if (
                item.recovery_heartbeat_id != recovery.id
                or item.recovery_at != recovery.received_at
            ):
                raise ValueError("gap_recovery_conflict")
            return item
        item.recovery_heartbeat_id, item.recovery_sequence, item.recovery_at = (
            recovery.id,
            recovery.sequence,
            recovery.received_at,
        )
        alert.updated_at = incident.updated_at = now
        incident.last_seen_at = max(incident.last_seen_at, recovery.received_at)
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            action="sensor.gap_recovered",
            resource_type="sensor_gap_episode",
            resource_id=item.id,
            request_id=recovery.id,
            metadata=AuditMetadata(reason_code="deterministic_rule"),
        )
    return item


def evaluate_timer(
    session: Session, scope: TenantScope, row: SensorGapTimer, now: datetime
) -> None:
    sensor = checked_sensor(session, scope, row.sensor_id, now)
    if (
        sensor.heartbeat_sequence != row.basis_sequence
        or (sensor.last_seen_at or sensor.created_at) != row.basis_at
    ):
        raise ValueError("timer_basis_unavailable")
    basis = heartbeat(session, scope, sensor.id, row.basis_sequence) if row.basis_sequence else None
    if (basis is not None and basis.id != row.basis_heartbeat_id) or (
        basis is None and row.basis_heartbeat_id is not None
    ):
        raise ValueError("timer_basis_unavailable")
    if overdue(row.basis_at, now):
        previous = session.scalar(
            select(SensorGapEpisode).where(
                SensorGapEpisode.tenant_id == scope.tenant_id,
                SensorGapEpisode.sensor_id == sensor.id,
                SensorGapEpisode.recovery_at.is_(None),
                SensorGapEpisode.basis_sequence < row.basis_sequence,
            )
        )
        if previous is not None:
            # A due timer may overtake the immutable recovery job. Reconcile
            # only the exact next accepted receipt; its job remains leased or
            # pending and will later confirm the same idempotent consequence.
            prior_basis = (
                heartbeat(session, scope, sensor.id, previous.basis_sequence)
                if previous.basis_sequence
                else None
            )
            recovery = heartbeat(session, scope, sensor.id, previous.basis_sequence + 1)
            prior_at = prior_basis.received_at if prior_basis else sensor.created_at
            if (
                recovery.previous_received_at != (prior_basis.received_at if prior_basis else None)
                or prior_at < sensor.created_at
                or recovery.received_at < prior_at
            ):
                raise ValueError("heartbeat_history_unavailable")
            episode(session, scope, sensor, prior_basis, recovery, now, row.spec_sha256)
            session.flush()
        gap = episode(session, scope, sensor, basis, None, now, row.spec_sha256)
        row.episode_id, row.outcome = gap.id, "overdue"
    else:
        row.outcome = "not_overdue"
    row.checked_at = now


def evaluate_heartbeat(
    session: Session, scope: TenantScope, row: HeartbeatGapJob, now: datetime
) -> None:
    sensor = checked_sensor(session, scope, row.sensor_id, now)
    receipt = heartbeat(session, scope, sensor.id, row.sequence)
    if (
        receipt.id != row.heartbeat_id
        or receipt.received_at != row.at
        or sensor.heartbeat_sequence < row.sequence
    ):
        raise ValueError("heartbeat_evidence_unavailable")
    basis = heartbeat(session, scope, sensor.id, row.basis_sequence) if row.basis_sequence else None
    basis_at = basis.received_at if basis else sensor.created_at
    if (
        receipt.previous_received_at != (basis.received_at if basis else None)
        or basis_at < sensor.created_at
        or receipt.received_at < basis_at
    ):
        raise ValueError("heartbeat_history_unavailable")
    if overdue(basis_at, receipt.received_at):
        gap = episode(session, scope, sensor, basis, receipt, now, row.spec_sha256)
        row.episode_id, row.outcome = gap.id, "gap_recovered"
    else:
        if (
            session.scalar(
                select(SensorGapEpisode.id).where(
                    SensorGapEpisode.tenant_id == scope.tenant_id,
                    SensorGapEpisode.sensor_id == sensor.id,
                    SensorGapEpisode.basis_sequence == row.basis_sequence,
                )
            )
            is not None
        ):
            raise ValueError("gap_interval_conflict")
        row.outcome = "no_gap"
