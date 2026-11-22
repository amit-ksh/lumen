"""Immutable policy approvals and durable, tenant-bound source expiry records."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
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


class RetentionPolicyRevision(Base):
    __tablename__ = "retention_policy_revisions"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "version", "completed_source_days", name="uq_retention_policy_duration"
        ),
        UniqueConstraint(
            "tenant_id", "version", "expired_session_days", name="uq_retention_policy_session_days"
        ),
        CheckConstraint(
            "expired_session_days IS NULL OR expired_session_days BETWEEN 1 AND 3650",
            name="session_duration",
        ),
        UniqueConstraint(
            "tenant_id",
            "version",
            "revoked_credential_days",
            name="uq_retention_policy_credential_days",
        ),
        CheckConstraint(
            "revoked_credential_days IS NULL OR revoked_credential_days BETWEEN 1 AND 3650",
            name="credential_duration",
        ),
        UniqueConstraint(
            "tenant_id",
            "version",
            "heartbeat_diagnostics_days",
            name="uq_retention_policy_heartbeat_days",
        ),
        CheckConstraint(
            "heartbeat_diagnostics_days IS NULL OR heartbeat_diagnostics_days BETWEEN 1 AND 3650",
            name="heartbeat_duration",
        ),
        UniqueConstraint(
            "tenant_id",
            "version",
            "closed_investigation_days",
            name="uq_retention_policy_investigation_days",
        ),
        CheckConstraint(
            "closed_investigation_days IS NULL OR closed_investigation_days BETWEEN 1 AND 3650",
            name="investigation_duration",
        ),
        CheckConstraint(
            "positive_evidence_days IS NULL OR positive_evidence_days BETWEEN 1 AND 3650",
            name="positive_evidence_duration",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_retention_policy_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version BETWEEN 1 AND 2147483647", name="version_range"),
        CheckConstraint(
            "completed_source_days IS NULL OR completed_source_days BETWEEN 1 AND 3650",
            name="duration",
        ),
        CheckConstraint(
            "length(rationale) BETWEEN 10 AND 500 AND rationale = btrim(rationale) "
            "AND rationale !~ '[[:cntrl:]]'",
            name="rationale",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), primary_key=True
    )
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    completed_source_days: Mapped[int | None] = mapped_column(Integer)
    expired_session_days: Mapped[int | None] = mapped_column(Integer)
    revoked_credential_days: Mapped[int | None] = mapped_column(Integer)
    heartbeat_diagnostics_days: Mapped[int | None] = mapped_column(Integer)
    closed_investigation_days: Mapped[int | None] = mapped_column(Integer)
    positive_evidence_days: Mapped[int | None] = mapped_column(Integer)
    rationale: Mapped[str] = mapped_column(String(500))
    approved_by: Mapped[UUID]
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RetentionRun(LeaseFields, Base):
    __tablename__ = "retention_runs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "source_session_id", name="uq_retention_run_source"),
        ForeignKeyConstraint(
            ["tenant_id", "source_session_id"],
            ["source_sessions.tenant_id", "source_sessions.id"],
            name="fk_retention_run_source",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "completion_id", "source_session_id"],
            [
                "source_completions.tenant_id",
                "source_completions.id",
                "source_completions.source_session_id",
            ],
            name="fk_retention_run_completion",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.completed_source_days",
            ],
            name="fk_retention_run_policy_duration",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_retention_run_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("retention_days BETWEEN 1 AND 3650", name="duration"),
        CheckConstraint(
            "eligible_after = source_ready_at + retention_days * INTERVAL '24 hours' "
            "AND fenced_at >= eligible_after",
            name="expiry_clock",
        ),
        CheckConstraint("available_at >= fenced_at", name="availability_clock"),
        CheckConstraint("finished_at IS NULL OR finished_at >= fenced_at", name="finish_clock"),
        CheckConstraint("phase BETWEEN 0 AND 9 AND (state = 'done') = (phase = 9)", name="phase"),
        *lease_checks("done"),
        *(
            CheckConstraint(f"{name} >= 0", name=f"{name}_nonnegative")
            for name in (
                "anchors_removed",
                "evaluations_removed",
                "tasks_removed",
                "results_removed",
                "admissions_removed",
                "candidates_removed",
                "jobs_removed",
                "batches_removed",
                "events_removed",
            )
        ),
        Index("ix_retention_runs_ready", "tenant_id", "state", "available_at", "fenced_at", "id"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(BigInteger, default=1, server_default=text("1"))
    source_session_id: Mapped[UUID]
    completion_id: Mapped[UUID]
    policy_version: Mapped[int] = mapped_column(Integer)
    retention_days: Mapped[int] = mapped_column(Integer)
    approved_by: Mapped[UUID]
    source_ready_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    eligible_after: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fenced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(16), default="pending", server_default="pending")
    phase: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    anchors_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    evaluations_removed: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default=text("0")
    )
    tasks_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    results_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    admissions_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    candidates_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    jobs_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    batches_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    events_removed: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))


class SessionRetentionRun(Base):
    __tablename__ = "session_retention_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.expired_session_days",
            ],
            name="fk_session_retention_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_session_retention_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("sessions_removed BETWEEN 0 AND 100", name="batch_size"),
        CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name="cutoff_clock",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    policy_version: Mapped[int]
    retention_days: Mapped[int]
    approved_by: Mapped[UUID]
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sessions_removed: Mapped[int]


class CredentialRetentionRun(Base):
    __tablename__ = "credential_retention_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.revoked_credential_days",
            ],
            name="fk_credential_retention_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_credential_retention_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("proofs_erased BETWEEN 0 AND 100", name="batch_size"),
        CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name="cutoff_clock",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    policy_version: Mapped[int]
    retention_days: Mapped[int]
    approved_by: Mapped[UUID]
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    proofs_erased: Mapped[int]


class HeartbeatRetentionRun(Base):
    __tablename__ = "heartbeat_retention_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.heartbeat_diagnostics_days",
            ],
            name="fk_heartbeat_retention_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_heartbeat_retention_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("diagnostics_erased BETWEEN 0 AND 100", name="batch_size"),
        CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name="cutoff_clock",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    policy_version: Mapped[int]
    retention_days: Mapped[int]
    approved_by: Mapped[UUID]
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    diagnostics_erased: Mapped[int]
