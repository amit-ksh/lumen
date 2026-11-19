from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class SavedFilter(Base):
    __tablename__ = "saved_filters"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "owner_id"],
            ["users.tenant_id", "users.id"],
            name="fk_saved_filters_tenant_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "owner_id", "resource", "name", name="uq_saved_filters_owner_resource_name"
        ),
        Index("ix_saved_filters_owner_last_saved", "tenant_id", "owner_id", "updated_at", "id"),
        CheckConstraint("version BETWEEN 1 AND 2147483647", name="version_range"),
        CheckConstraint("schema_version = 1", name="schema_version"),
        CheckConstraint("resource IN ('events', 'alerts', 'incidents')", name="resource"),
        CheckConstraint(
            "length(name) BETWEEN 1 AND 64 AND name = btrim(name) AND name !~ "
            "'[[:cntrl:]]' AND name = normalize(name, NFC)",
            name="name_format",
        ),
        CheckConstraint(
            "jsonb_typeof(filters) = 'object' AND octet_length(filters::text) <= 4096",
            name="filters_bound",
        ),
        CheckConstraint(
            "CASE WHEN resource = 'events' THEN filters - ARRAY['device_id','sensor_id',"
            "'capture_segment_id','source_session_id','origin_ip','responder_ip',"
            "'transport','identity_status','time_quality','observed_from',"
            "'observed_until','origin_port','responder_port']::text[] = '{}'::jsonb "
            "WHEN resource = 'alerts' THEN filters - ARRAY['kind','rule_id','severity',"
            "'device_id','sensor_id','created_from','created_until']::text[] = "
            "'{}'::jsonb ELSE filters - ARRAY['kind','rule_id','severity','device_id',"
            "'sensor_id','created_from','created_until','status']::text[] = '{}'::jsonb "
            "END",
            name="filter_keys",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    owner_id: Mapped[UUID] = mapped_column()
    resource: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(64))
    schema_version: Mapped[int] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer)
    filters: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SavedFilterRetentionPolicy(Base):
    __tablename__ = "saved_filter_retention_policies"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "owner_id"],
            ["users.tenant_id", "users.id"],
            name="fk_filter_retention_policy_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id",
            "owner_id",
            "version",
            "retention_days",
            name="uq_filter_retention_policy_days",
        ),
        CheckConstraint("version BETWEEN 1 AND 2147483647", name="version_range"),
        CheckConstraint("retention_days IS NULL OR retention_days BETWEEN 1 AND 3650", name="days"),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    retention_days: Mapped[int | None]
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SavedFilterRetentionRun(Base):
    __tablename__ = "saved_filter_retention_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "owner_id", "policy_version", "retention_days"],
            [
                "saved_filter_retention_policies.tenant_id",
                "saved_filter_retention_policies.owner_id",
                "saved_filter_retention_policies.version",
                "saved_filter_retention_policies.retention_days",
            ],
            name="fk_filter_retention_run_policy",
            ondelete="RESTRICT",
        ),
        CheckConstraint("filters_removed BETWEEN 0 AND 100", name="batch_size"),
        CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name="cutoff_clock",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    policy_version: Mapped[int]
    retention_days: Mapped[int]
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cutoff_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    includes_events: Mapped[bool]
    filters_removed: Mapped[int]


class SavedFilterExpiry(Base):
    """A retained identity and age marker without the private name or predicate."""

    __tablename__ = "saved_filter_expiries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "owner_id", "run_id"],
            [
                "saved_filter_retention_runs.tenant_id",
                "saved_filter_retention_runs.owner_id",
                "saved_filter_retention_runs.id",
            ],
            name="fk_filter_expiry_run",
            ondelete="RESTRICT",
        ),
        CheckConstraint("resource IN ('events', 'alerts', 'incidents')", name="resource"),
        CheckConstraint("deleted_version BETWEEN 1 AND 2147483647", name="version_range"),
        Index("ix_saved_filter_expiries_run", "tenant_id", "owner_id", "run_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(primary_key=True)
    filter_id: Mapped[UUID] = mapped_column(primary_key=True)
    run_id: Mapped[UUID]
    resource: Mapped[str] = mapped_column(String(16))
    deleted_version: Mapped[int]
    last_saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
