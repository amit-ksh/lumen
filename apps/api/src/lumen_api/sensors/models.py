from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from lumen_contracts.machine import ReportedCaptureState as ReportedCaptureState
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    FetchedValue,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from lumen_api.db import Base


class CaptureMode(StrEnum):
    FIXTURE = "fixture"
    PCAP_REPLAY = "pcap_replay"
    LIVE = "live"


class Sensor(Base):
    __tablename__ = "sensors"
    # Do not RETURN later-added server-default columns: inserts must stay valid on older schemas.
    __mapper_args__ = {"eager_defaults": False}
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", "created_at", name="uq_sensors_enrollment_binding"),
        UniqueConstraint("tenant_id", "id", name="uq_sensors_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "id", "capture_segment_id", name="uq_sensors_tenant_id_segment"
        ),
        UniqueConstraint("tenant_id", "slug", name="uq_sensors_tenant_slug"),
        ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_sensors_tenant_segment",
            ondelete="RESTRICT",
        ),
        CheckConstraint("slug ~ '^[a-z][a-z0-9-]{1,62}$'", name="slug_format"),
        CheckConstraint("length(trim(name)) BETWEEN 1 AND 100", name="name_length"),
        CheckConstraint(
            "sensor_interface IS NULL OR length(trim(sensor_interface)) BETWEEN 1 AND 100",
            name="interface_length",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "(last_seen_at IS NULL AND heartbeat_sequence = 0) OR "
            "(last_seen_at IS NOT NULL AND heartbeat_sequence >= 1 AND last_seen_at >= created_at)",
            name="heartbeat_consistency",
        ),
        Index("ix_sensors_tenant_segment", "tenant_id", "capture_segment_id", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    capture_segment_id: Mapped[UUID]
    slug: Mapped[str] = mapped_column(String(63))
    name: Mapped[str] = mapped_column(String(100))
    capture_mode: Mapped[CaptureMode] = mapped_column(
        Enum(
            CaptureMode,
            native_enum=False,
            create_constraint=True,
            values_callable=lambda cls: [item.value for item in cls],
            name="sensor_capture_mode",
        )
    )
    sensor_interface: Mapped[str | None] = mapped_column(String(100))
    version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_sequence: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    # Per-sensor opt-in for synthetic DNS enrichment (ADR-0047); the workspace switch also applies.
    # Server default and deferred, so reads and inserts stay valid against an older schema.
    dns_enrichment_opt_in: Mapped[bool] = mapped_column(
        Boolean, server_default=text("false"), deferred=True
    )
    # Per-sensor opt-in for synthetic passive identity (ADR-0048); same deferred server default.
    passive_identity_opt_in: Mapped[bool] = mapped_column(
        Boolean, server_default=text("false"), deferred=True
    )
    # Per-sensor opt-in for the QNX lab tap (ADR-0065 point 4); same deferred server default.
    qnx_lab_tap_opt_in: Mapped[bool] = mapped_column(
        Boolean, server_default=text("false"), deferred=True
    )


class SensorCredential(Base):
    __tablename__ = "sensor_credentials"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_sensor_credentials_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "sensor_id", "id", name="uq_sensor_credentials_tenant_sensor_id"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id"],
            ["sensors.tenant_id", "sensors.id"],
            name="fk_sensor_credentials_tenant_sensor",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_sensor_credentials_tenant_creator",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "revoked_by_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_sensor_credentials_tenant_revoker",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "proof_erasure_run_id"],
            ["credential_retention_runs.tenant_id", "credential_retention_runs.id"],
            name="fk_sensor_credentials_proof_erasure",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(proof_erasure_run_id IS NULL AND token_hash IS NOT NULL AND key_id IS NOT NULL "
            "AND token_hash ~ '^[a-f0-9]{64}$' AND key_id ~ '^[a-f0-9]{64}$') OR "
            "(proof_erasure_run_id IS NOT NULL AND revoked_at IS NOT NULL "
            "AND token_hash IS NULL AND key_id IS NULL)",
            name="proof_hash_format",
        ),
        Index(
            "ix_sensor_credentials_erasable",
            "tenant_id",
            "revoked_at",
            "id",
            postgresql_where=text("proof_erasure_run_id IS NULL AND revoked_at IS NOT NULL"),
        ),
        CheckConstraint(
            "(revoked_at IS NULL AND revoked_by_user_id IS NULL AND revocation_reason IS NULL) OR "
            "(revoked_at IS NOT NULL AND revoked_by_user_id IS NOT NULL "
            "AND revocation_reason IS NOT NULL "
            "AND length(trim(revocation_reason)) BETWEEN 10 AND 500 "
            "AND revoked_at >= created_at)",
            name="revocation_consistency",
        ),
        Index(
            "uq_sensor_credentials_one_current",
            "tenant_id",
            "sensor_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    sensor_id: Mapped[UUID]
    token_hash: Mapped[str | None] = mapped_column(String(64))
    key_id: Mapped[str | None] = mapped_column(String(64))
    proof_erasure_run_id: Mapped[UUID | None] = mapped_column(deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by_user_id: Mapped[UUID]
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by_user_id: Mapped[UUID | None]
    revocation_reason: Mapped[str | None] = mapped_column(String(500))


class SensorHeartbeat(Base):
    __tablename__ = "sensor_heartbeats"
    # New receipts use the database's implicit NULL without writing the erasure marker.
    __mapper_args__ = {"eager_defaults": False}
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "sensor_id",
            "id",
            "sequence",
            "received_at",
            name="uq_heartbeat_fact_binding",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_sensor_heartbeats_tenant_id_id"),
        UniqueConstraint("tenant_id", "sensor_id", "heartbeat_id", name="uq_sensor_heartbeats_key"),
        UniqueConstraint(
            "tenant_id", "sensor_id", "sequence", name="uq_sensor_heartbeats_sequence"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id"],
            ["sensors.tenant_id", "sensors.id"],
            name="fk_sensor_heartbeats_tenant_sensor",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "credential_id"],
            [
                "sensor_credentials.tenant_id",
                "sensor_credentials.sensor_id",
                "sensor_credentials.id",
            ],
            name="fk_sensor_heartbeats_same_sensor_credential",
            ondelete="RESTRICT",
        ),
        CheckConstraint("request_hash ~ '^[a-f0-9]{64}$'", name="request_hash_format"),
        CheckConstraint("sequence >= 1", name="sequence_positive"),
        CheckConstraint(
            "previous_received_at IS NULL OR previous_received_at <= received_at", name="time_order"
        ),
        CheckConstraint("capture_drops IS NULL OR capture_drops >= 0", name="drops_nonnegative"),
        CheckConstraint(
            "pending_records IS NULL OR pending_records BETWEEN 0 AND 1000000",
            name="backlog_bounds",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "diagnostic_erasure_run_id"],
            ["heartbeat_retention_runs.tenant_id", "heartbeat_retention_runs.id"],
            name="fk_sensor_heartbeats_diagnostic_erasure",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(diagnostic_erasure_run_id IS NULL AND reported_capture_state IS NOT NULL) OR "
            "(diagnostic_erasure_run_id IS NOT NULL AND reported_capture_state IS NULL "
            "AND forwarder_version IS NULL AND zeek_version IS NULL "
            "AND capture_drops IS NULL AND pending_records IS NULL)",
            name="diagnostic_erasure",
        ),
        Index(
            "ix_sensor_heartbeats_erasable",
            "tenant_id",
            "received_at",
            "id",
            postgresql_where=text("diagnostic_erasure_run_id IS NULL"),
        ),
        Index(
            "ix_sensor_heartbeats_tenant_sensor_time", "tenant_id", "sensor_id", "received_at", "id"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    sensor_id: Mapped[UUID]
    credential_id: Mapped[UUID]
    heartbeat_id: Mapped[UUID]
    sequence: Mapped[int] = mapped_column(BigInteger)
    request_hash: Mapped[str] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    previous_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    forwarder_version: Mapped[str | None] = mapped_column(String(32))
    zeek_version: Mapped[str | None] = mapped_column(String(32))
    diagnostic_erasure_run_id: Mapped[UUID | None] = mapped_column(
        deferred=True, server_default=FetchedValue()
    )
    reported_capture_state: Mapped[ReportedCaptureState | None] = mapped_column(
        Enum(
            ReportedCaptureState,
            native_enum=False,
            create_constraint=True,
            values_callable=lambda cls: [item.value for item in cls],
            name="reported_capture_state",
        )
    )
    capture_drops: Mapped[int | None] = mapped_column(BigInteger)
    pending_records: Mapped[int | None] = mapped_column(Integer)
