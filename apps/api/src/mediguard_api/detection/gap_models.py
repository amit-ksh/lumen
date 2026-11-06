from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base
from mediguard_api.detection.leases import LeaseFields, lease_checks
from mediguard_api.detection.models import RuleDefinition  # noqa: F401 — register rule FK target


def rule_fk(name: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["rule_id", "rule_version", "spec_sha256"],
        ["rule_definitions.rule_id", "rule_definitions.version", "rule_definitions.spec_sha256"],
        name=name,
        ondelete="RESTRICT",
    )


def receipt_fk(prefix: str, name: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", "sensor_id", prefix + "heartbeat_id", prefix + "sequence", prefix + "at"],
        [
            "sensor_heartbeats.tenant_id",
            "sensor_heartbeats.sensor_id",
            "sensor_heartbeats.id",
            "sensor_heartbeats.sequence",
            "sensor_heartbeats.received_at",
        ],
        name=name,
        ondelete="RESTRICT",
    )


class SensorVisibilityClock(Base):
    __tablename__ = "sensor_visibility_clocks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "enrolled_at"],
            ["sensors.tenant_id", "sensors.id", "sensors.created_at"],
            name="fk_visibility_clock_sensor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("evaluated_at IS NULL OR evaluated_at>=enrolled_at", name="clock_order"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    sensor_id: Mapped[UUID] = mapped_column(primary_key=True)
    enrolled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SensorGapEpisode(Base):
    __tablename__ = "sensor_gap_episodes"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "id", "sensor_id", "basis_sequence", name="uq_gap_episode_binding"
        ),
        UniqueConstraint("tenant_id", "id", name="uq_gap_episode_tenant_id"),
        UniqueConstraint("tenant_id", "sensor_id", "basis_sequence", name="uq_gap_episode_basis"),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "capture_segment_id"],
            ["sensors.tenant_id", "sensors.id", "sensors.capture_segment_id"],
            name="fk_gap_episode_segment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "enrolled_at"],
            ["sensors.tenant_id", "sensors.id", "sensors.created_at"],
            name="fk_gap_episode_enrollment",
            ondelete="RESTRICT",
        ),
        receipt_fk("basis_", "fk_gap_episode_basis_receipt"),
        receipt_fk("recovery_", "fk_gap_episode_recovery_receipt"),
        rule_fk("fk_gap_episode_rule"),
        CheckConstraint("rule_id='SYS-001' AND rule_version=1", name="rule"),
        CheckConstraint("capture_mode IN ('fixture','pcap_replay','live')", name="capture_mode"),
        CheckConstraint(
            "basis_sequence >= 0 AND ((basis_sequence=0 AND basis_heartbeat_id IS "
            "NULL AND basis_at=enrolled_at AND reason='never_seen_overdue') OR "
            "(basis_sequence>0 AND basis_heartbeat_id IS NOT NULL AND "
            "reason='heartbeat_overdue'))",
            name="basis",
        ),
        CheckConstraint(
            "started_at=basis_at+interval '180 seconds 1 microsecond' AND detected_at>=started_at",
            name="threshold",
        ),
        CheckConstraint(
            "(recovery_heartbeat_id IS NULL AND recovery_sequence IS NULL AND "
            "recovery_at IS NULL) OR (recovery_heartbeat_id IS NOT NULL AND "
            "recovery_sequence IS NOT NULL AND recovery_sequence=basis_sequence+1 "
            "AND recovery_at IS NOT NULL AND "
            "recovery_at>=started_at)",
            name="recovery",
        ),
        Index(
            "uq_gap_episode_open",
            "tenant_id",
            "sensor_id",
            unique=True,
            postgresql_where=text("recovery_at IS NULL"),
        ),
        Index("ix_gap_episode_sensor_time", "tenant_id", "sensor_id", "started_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    sensor_id: Mapped[UUID]
    capture_segment_id: Mapped[UUID]
    capture_mode: Mapped[str] = mapped_column(String(12))
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    spec_sha256: Mapped[str] = mapped_column(String(64))
    enrolled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    basis_heartbeat_id: Mapped[UUID | None]
    basis_sequence: Mapped[int] = mapped_column(BigInteger)
    basis_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(24))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recovery_heartbeat_id: Mapped[UUID | None]
    recovery_sequence: Mapped[int | None] = mapped_column(BigInteger)
    recovery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SensorGapAlert(Base):
    __tablename__ = "sensor_gap_alerts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_gap_alert_tenant_id"),
        UniqueConstraint("tenant_id", "id", "episode_id", name="uq_gap_alert_episode_binding"),
        UniqueConstraint("tenant_id", "episode_id", name="uq_gap_alert_episode"),
        ForeignKeyConstraint(
            ["tenant_id", "episode_id"],
            ["sensor_gap_episodes.tenant_id", "sensor_gap_episodes.id"],
            name="fk_gap_alert_episode",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "severity='low' AND evidence_confidence='high' AND "
            "identity_confidence='unknown' AND time_basis='server_time'",
            name="v1_classification",
        ),
        CheckConstraint("updated_at>=created_at", name="metadata_time"),
        Index("ix_gap_alerts_tenant_time", "tenant_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    episode_id: Mapped[UUID]
    severity: Mapped[str] = mapped_column(String(8))
    evidence_confidence: Mapped[str] = mapped_column(String(8))
    identity_confidence: Mapped[str] = mapped_column(String(8))
    time_basis: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(600))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SensorGapIncident(Base):
    __tablename__ = "sensor_gap_incidents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_gap_incident_tenant_id"),
        UniqueConstraint("tenant_id", "episode_id", name="uq_gap_incident_episode"),
        ForeignKeyConstraint(
            ["tenant_id", "alert_id", "episode_id"],
            ["sensor_gap_alerts.tenant_id", "sensor_gap_alerts.id", "sensor_gap_alerts.episode_id"],
            name="fk_gap_incident_alert",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "assigned_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_gap_incident_assignee",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('open','under_review','resolved') AND version>=1 AND severity_max='low'",
            name="lifecycle",
        ),
        CheckConstraint(
            "(status='resolved' AND resolved_at IS NOT NULL AND "
            "length(trim(resolution_reason)) BETWEEN 10 AND 500 AND "
            "resolution_reason IS NOT NULL) OR (status<>'resolved' AND resolved_at "
            "IS NULL AND resolution_reason IS NULL)",
            name="resolution",
        ),
        CheckConstraint("last_seen_at>=first_seen_at AND updated_at>=created_at", name="times"),
        Index("ix_gap_incidents_tenant_time", "tenant_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    episode_id: Mapped[UUID]
    alert_id: Mapped[UUID]
    status: Mapped[str] = mapped_column(String(16))
    severity_max: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(String(600))
    version: Mapped[int] = mapped_column(Integer)
    assigned_user_id: Mapped[UUID | None]
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_reason: Mapped[str | None] = mapped_column(String(500))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class HeartbeatGapJob(LeaseFields, Base):
    __tablename__ = "heartbeat_gap_jobs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "heartbeat_id", "rule_version", name="uq_gap_job_heartbeat"),
        receipt_fk("", "fk_gap_job_receipt"),
        ForeignKeyConstraint(
            ["tenant_id", "episode_id", "sensor_id", "basis_sequence"],
            [
                "sensor_gap_episodes.tenant_id",
                "sensor_gap_episodes.id",
                "sensor_gap_episodes.sensor_id",
                "sensor_gap_episodes.basis_sequence",
            ],
            name="fk_gap_job_episode",
            ondelete="RESTRICT",
        ),
        rule_fk("fk_gap_job_rule"),
        *lease_checks("done"),
        CheckConstraint(
            "rule_id='SYS-001' AND rule_version=1 AND sequence=basis_sequence+1 AND sequence>=1",
            name="rule_sequence",
        ),
        CheckConstraint("provenance IN ('acceptance','legacy_backfill')", name="provenance"),
        CheckConstraint(
            "(state='done' AND ((outcome='no_gap' AND episode_id IS NULL) OR "
            "(outcome='gap_recovered' AND episode_id IS NOT NULL)) AND outcome IS "
            "NOT NULL) OR (state<>'done' AND outcome IS NULL AND episode_id IS NULL)",
            name="result",
        ),
        Index("ix_gap_jobs_ready", "tenant_id", "state", "available_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    sensor_id: Mapped[UUID]
    heartbeat_id: Mapped[UUID]
    sequence: Mapped[int] = mapped_column(BigInteger)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    basis_sequence: Mapped[int] = mapped_column(BigInteger)
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    spec_sha256: Mapped[str] = mapped_column(String(64))
    provenance: Mapped[str] = mapped_column(String(16))
    state: Mapped[str] = mapped_column(String(16))
    outcome: Mapped[str | None] = mapped_column(String(16))
    episode_id: Mapped[UUID | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SensorGapTimer(LeaseFields, Base):
    __tablename__ = "sensor_gap_timers"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "sensor_id", "basis_sequence", "rule_version", name="uq_gap_timer_basis"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "enrolled_at"],
            ["sensors.tenant_id", "sensors.id", "sensors.created_at"],
            name="fk_gap_timer_enrollment",
            ondelete="RESTRICT",
        ),
        receipt_fk("basis_", "fk_gap_timer_basis_receipt"),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "sensor_id",
                "superseding_heartbeat_id",
                "superseding_sequence",
                "finished_at",
            ],
            [
                "sensor_heartbeats.tenant_id",
                "sensor_heartbeats.sensor_id",
                "sensor_heartbeats.id",
                "sensor_heartbeats.sequence",
                "sensor_heartbeats.received_at",
            ],
            name="fk_gap_timer_superseding_receipt",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "episode_id", "sensor_id", "basis_sequence"],
            [
                "sensor_gap_episodes.tenant_id",
                "sensor_gap_episodes.id",
                "sensor_gap_episodes.sensor_id",
                "sensor_gap_episodes.basis_sequence",
            ],
            name="fk_gap_timer_episode",
            ondelete="RESTRICT",
        ),
        rule_fk("fk_gap_timer_rule"),
        *(
            check
            for check in lease_checks("done")
            if check.name not in {"queue_state", "finish_shape"}
        ),
        CheckConstraint(
            "state IN ('pending','leased','done','failed','superseded')", name="queue_state"
        ),
        CheckConstraint(
            "(state IN ('done','superseded')) = (finished_at IS NOT NULL)", name="finish_shape"
        ),
        CheckConstraint(
            "rule_id='SYS-001' AND rule_version=1 AND basis_sequence>=0", name="rule_sequence"
        ),
        CheckConstraint(
            "(basis_sequence=0 AND basis_heartbeat_id IS NULL AND "
            "basis_at=enrolled_at) OR (basis_sequence>0 AND basis_heartbeat_id IS "
            "NOT NULL)",
            name="basis",
        ),
        CheckConstraint(
            "(state='superseded' AND superseding_heartbeat_id IS NOT NULL AND "
            "superseding_sequence IS NOT NULL AND superseding_sequence=basis_sequence+1) "
            "OR (state<>'superseded' AND "
            "superseding_heartbeat_id IS NULL AND superseding_sequence IS NULL)",
            name="superseding",
        ),
        CheckConstraint(
            "(state='done' AND checked_at IS NOT NULL AND outcome IS NOT NULL AND "
            "((outcome='overdue' AND episode_id IS NOT NULL) OR "
            "(outcome='not_overdue' AND episode_id IS NULL))) OR (state<>'done' AND "
            "checked_at IS NULL AND outcome IS NULL AND episode_id IS NULL)",
            name="result",
        ),
        Index("ix_gap_timers_ready", "tenant_id", "state", "available_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    sensor_id: Mapped[UUID]
    enrolled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    basis_heartbeat_id: Mapped[UUID | None]
    basis_sequence: Mapped[int] = mapped_column(BigInteger)
    basis_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    spec_sha256: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16))
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(16))
    episode_id: Mapped[UUID | None]
    superseding_heartbeat_id: Mapped[UUID | None]
    superseding_sequence: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
