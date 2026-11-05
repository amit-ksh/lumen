from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediguard_api.detection.gap_models import (
    HeartbeatGapJob,
    SensorGapTimer,
    SensorVisibilityClock,
)
from mediguard_api.detection.rules import SYS_SPEC, spec_digest
from mediguard_api.errors import ApiError
from mediguard_api.sensors.models import Sensor, SensorHeartbeat


def deadline(basis: datetime) -> datetime:
    try:
        return basis + timedelta(seconds=180, microseconds=1)
    except OverflowError:
        return datetime.max.replace(tzinfo=UTC)


def overdue(basis: datetime, now: datetime) -> bool:
    return now - basis > timedelta(seconds=180)


def schedule_enrollment(session: Session, sensor: Sensor, now: datetime) -> None:
    session.add(
        SensorVisibilityClock(
            tenant_id=sensor.tenant_id,
            sensor_id=sensor.id,
            enrolled_at=sensor.created_at,
            evaluated_at=None,
        )
    )
    session.add(
        SensorGapTimer(
            tenant_id=sensor.tenant_id,
            sensor_id=sensor.id,
            enrolled_at=sensor.created_at,
            basis_heartbeat_id=None,
            basis_sequence=0,
            basis_at=sensor.created_at,
            rule_id="SYS-001",
            rule_version=1,
            spec_sha256=spec_digest(SYS_SPEC),
            state="pending",
            created_at=now,
            available_at=deadline(sensor.created_at),
        )
    )


def schedule_heartbeat(session: Session, sensor: Sensor, receipt: SensorHeartbeat) -> None:
    clock = session.scalar(
        select(SensorVisibilityClock)
        .where(
            SensorVisibilityClock.tenant_id == sensor.tenant_id,
            SensorVisibilityClock.sensor_id == sensor.id,
        )
        .with_for_update()
    )
    if clock is None:
        raise ApiError(503, "sensor_schedule_unavailable", "Sensor schedule is unavailable")
    if clock.evaluated_at is not None and receipt.received_at < clock.evaluated_at:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")
    previous = session.scalar(
        select(SensorGapTimer)
        .where(
            SensorGapTimer.tenant_id == sensor.tenant_id,
            SensorGapTimer.sensor_id == sensor.id,
            SensorGapTimer.basis_sequence == receipt.sequence - 1,
            SensorGapTimer.rule_version == 1,
        )
        .with_for_update()
    )
    if previous is None:
        raise ApiError(503, "sensor_schedule_unavailable", "Sensor schedule is unavailable")
    if previous.state in {"pending", "leased"}:
        previous.state = "superseded"
        previous.finished_at = receipt.received_at
        previous.superseding_heartbeat_id, previous.superseding_sequence = (
            receipt.id,
            receipt.sequence,
        )
        previous.lease_token = previous.lease_until = None
    digest = spec_digest(SYS_SPEC)
    session.add(
        SensorGapTimer(
            tenant_id=sensor.tenant_id,
            sensor_id=sensor.id,
            enrolled_at=sensor.created_at,
            basis_heartbeat_id=receipt.id,
            basis_sequence=receipt.sequence,
            basis_at=receipt.received_at,
            rule_id="SYS-001",
            rule_version=1,
            spec_sha256=digest,
            state="pending",
            created_at=receipt.received_at,
            available_at=deadline(receipt.received_at),
        )
    )
    session.add(
        HeartbeatGapJob(
            tenant_id=sensor.tenant_id,
            sensor_id=sensor.id,
            heartbeat_id=receipt.id,
            sequence=receipt.sequence,
            at=receipt.received_at,
            basis_sequence=receipt.sequence - 1,
            rule_id="SYS-001",
            rule_version=1,
            spec_sha256=digest,
            state="pending",
            provenance="acceptance",
            created_at=receipt.received_at,
            available_at=receipt.received_at,
        )
    )
