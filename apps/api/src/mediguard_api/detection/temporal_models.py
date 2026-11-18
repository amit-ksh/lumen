from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class SourceWindowClock(Base):
    __tablename__ = "source_window_clocks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "source_session_id"],
            ["source_sessions.tenant_id", "source_sessions.id"],
            ondelete="RESTRICT",
            name="fk_window_clock_source",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "completion_id", "source_session_id"],
            [
                "source_completions.tenant_id",
                "source_completions.id",
                "source_completions.source_session_id",
            ],
            ondelete="RESTRICT",
            name="fk_window_clock_completion",
        ),
        CheckConstraint(
            "(completion_id IS NULL) = (finalized_at IS NULL)", name="completion_shape"
        ),
        CheckConstraint("(max_observed_at IS NULL) = (watermark_at IS NULL)", name="clock_shape"),
        CheckConstraint("watermark_at <= max_observed_at", name="clock_order"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    source_session_id: Mapped[UUID] = mapped_column(primary_key=True)
    max_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    watermark_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completion_id: Mapped[UUID | None]
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WindowAdmission(Base):
    __tablename__ = "window_admissions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "event_id", "source_session_id"],
            ["network_events.tenant_id", "network_events.id", "network_events.source_session_id"],
            ondelete="RESTRICT",
            name="fk_window_admission_event",
        ),
        CheckConstraint(
            "status IN ('eligible','late_excluded','skew_excluded')", name="time_status"
        ),
        CheckConstraint("basis IN ('acceptance','legacy_backfill')", name="basis"),
        Index("ix_window_admission_source", "tenant_id", "source_session_id", "status"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    source_session_id: Mapped[UUID]
    status: Mapped[str] = mapped_column(String(16))
    basis: Mapped[str] = mapped_column(String(16))
    watermark_before: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    admitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FailureWindowAnchor(Base):
    __tablename__ = "failure_window_anchors"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "event_id",
            "evaluation_id",
            "source_session_id",
            "device_id",
            name="uq_failure_anchor_binding",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "event_id", "source_session_id", "device_id"],
            [
                "network_events.tenant_id",
                "network_events.id",
                "network_events.source_session_id",
                "network_events.device_id",
            ],
            ondelete="RESTRICT",
            name="fk_failure_anchor_event",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "evaluation_id", "event_id", "rule_id", "rule_version"],
            [
                "rule_evaluations.tenant_id",
                "rule_evaluations.id",
                "rule_evaluations.event_id",
                "rule_evaluations.rule_id",
                "rule_evaluations.rule_version",
            ],
            ondelete="RESTRICT",
            name="fk_failure_anchor_evaluation",
        ),
        CheckConstraint("rule_id = 'NET-003' AND rule_version = 1", name="rule"),
        CheckConstraint("qualifying_count BETWEEN 1 AND 10000", name="count_bound"),
        Index("ix_failure_anchor_source", "tenant_id", "source_session_id", "finalized_at"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    evaluation_id: Mapped[UUID]
    source_session_id: Mapped[UUID]
    device_id: Mapped[UUID]
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    qualifying_count: Mapped[int] = mapped_column(Integer)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FailureWindowSnapshot(Base):
    __tablename__ = "failure_window_snapshots"
    __table_args__ = (
        Index("ix_failure_snapshots_source", "tenant_id", "source_session_id", "id"),
        UniqueConstraint(
            "tenant_id", "anchor_event_id", "qualifying_count", name="uq_failure_snapshot_count"
        ),
        UniqueConstraint(
            "tenant_id", "id", "source_session_id", "device_id", name="uq_failure_snapshot_binding"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "anchor_event_id", "evaluation_id", "source_session_id", "device_id"],
            [
                "failure_window_anchors.tenant_id",
                "failure_window_anchors.event_id",
                "failure_window_anchors.evaluation_id",
                "failure_window_anchors.source_session_id",
                "failure_window_anchors.device_id",
            ],
            ondelete="RESTRICT",
            name="fk_failure_snapshot_anchor",
        ),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "evaluation_id",
                "device_id",
                "rule_id",
                "rule_version",
                "evaluation_outcome",
            ],
            [
                "rule_evaluations.tenant_id",
                "rule_evaluations.id",
                "rule_evaluations.device_id",
                "rule_evaluations.rule_id",
                "rule_evaluations.rule_version",
                "rule_evaluations.outcome",
            ],
            ondelete="RESTRICT",
            name="fk_failure_snapshot_positive",
        ),
        CheckConstraint(
            "rule_id = 'NET-003' AND rule_version = 1 AND evaluation_outcome = 'matched'",
            name="positive",
        ),
        CheckConstraint("qualifying_count BETWEEN 5 AND 10000", name="count_bound"),
        Index("ix_failure_snapshots_evaluation", "tenant_id", "evaluation_id", "recorded_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    anchor_event_id: Mapped[UUID]
    evaluation_id: Mapped[UUID]
    source_session_id: Mapped[UUID]
    device_id: Mapped[UUID]
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    evaluation_outcome: Mapped[str] = mapped_column(String(16))
    qualifying_count: Mapped[int] = mapped_column(Integer)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FailureWindowWitness(Base):
    __tablename__ = "failure_window_witnesses"
    __table_args__ = (
        Index(
            "ix_failure_witnesses_source",
            "tenant_id",
            "source_session_id",
            "snapshot_id",
            "position",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "snapshot_id", "source_session_id", "device_id"],
            [
                "failure_window_snapshots.tenant_id",
                "failure_window_snapshots.id",
                "failure_window_snapshots.source_session_id",
                "failure_window_snapshots.device_id",
            ],
            ondelete="RESTRICT",
            name="fk_failure_witness_snapshot",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "event_id", "source_session_id", "device_id"],
            [
                "network_events.tenant_id",
                "network_events.id",
                "network_events.source_session_id",
                "network_events.device_id",
            ],
            ondelete="RESTRICT",
            name="fk_failure_witness_event",
        ),
        UniqueConstraint("tenant_id", "snapshot_id", "event_id", name="uq_failure_witness_event"),
        CheckConstraint("position BETWEEN 0 AND 4", name="sample_bound"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[UUID]
    source_session_id: Mapped[UUID]
    device_id: Mapped[UUID]
