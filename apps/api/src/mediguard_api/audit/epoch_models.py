"""Durable, tenant-owned receipt for an approved audit epoch."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class AuditEpochSeal(Base):
    __tablename__ = "audit_epoch_seals"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_audit_epoch_seal_tenant"),
        UniqueConstraint("tenant_id", "audit_id", name="uq_audit_epoch_seal_audit"),
        ForeignKeyConstraint(
            ["tenant_id", "audit_id", "actor_id", "audit_resource_type", "id", "audit_action"],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_audit_epoch_seal_audit",
            ondelete="RESTRICT",
        ),
        CheckConstraint("format_version = 1", name="audit_epoch_seals_version"),
        CheckConstraint(
            "retention_days BETWEEN 1 AND 3650 AND max_entries BETWEEN 1 AND 10000 AND "
            "through_sequence > 0 AND through_sequence <= head_sequence AND "
            "head_sequence <= max_entries AND head_sequence < 10000",
            name="audit_epoch_seals_bounds",
        ),
        CheckConstraint(
            "isfinite(checked_at) AND isfinite(cutoff) AND isfinite(latest_occurred_at) AND "
            "latest_occurred_at <= cutoff AND cutoff < checked_at",
            name="audit_epoch_seals_clocks",
        ),
        CheckConstraint(
            "through_hash ~ '^[0-9a-f]{64}$' AND head_hash ~ '^[0-9a-f]{64}$' AND "
            "dependency_sha256 ~ '^[0-9a-f]{64}$' AND plan_sha256 ~ '^[0-9a-f]{64}$'",
            name="audit_epoch_seals_digests",
        ),
        CheckConstraint(
            "audit_action = 'retention.audit_epoch_sealed' AND "
            "audit_resource_type = 'audit_epoch_seal'",
            name="audit_epoch_seals_vocabulary",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    actor_id: Mapped[UUID]
    audit_id: Mapped[UUID]
    audit_action: Mapped[str] = mapped_column(
        String(64), server_default="retention.audit_epoch_sealed"
    )
    audit_resource_type: Mapped[str] = mapped_column(String(48), server_default="audit_epoch_seal")
    format_version: Mapped[int] = mapped_column(Integer, server_default="1")
    retention_days: Mapped[int]
    max_entries: Mapped[int]
    through_sequence: Mapped[int] = mapped_column(BigInteger)
    head_sequence: Mapped[int] = mapped_column(BigInteger)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cutoff: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    latest_occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    through_hash: Mapped[str] = mapped_column(String(64))
    head_hash: Mapped[str] = mapped_column(String(64))
    dependency_sha256: Mapped[str] = mapped_column(String(64))
    plan_sha256: Mapped[str] = mapped_column(String(64))
