from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class SourceSession(Base):
    __tablename__ = "source_sessions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_source_sessions_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "sensor_id", "id", name="uq_source_sessions_tenant_sensor_id"
        ),
        UniqueConstraint(
            "tenant_id",
            "sensor_id",
            "id",
            "capture_segment_id",
            "fixture_id",
            name="uq_source_sessions_event_binding",
        ),
        UniqueConstraint(
            "tenant_id",
            "sensor_id",
            "fixture_id",
            "simulation_run_id",
            name="uq_source_sessions_replay_identity",
            postgresql_nulls_not_distinct=True,
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "capture_segment_id"],
            ["sensors.tenant_id", "sensors.id", "sensors.capture_segment_id"],
            name="fk_source_sessions_sensor_segment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "created_credential_id"],
            [
                "sensor_credentials.tenant_id",
                "sensor_credentials.sensor_id",
                "sensor_credentials.id",
            ],
            name="fk_source_sessions_sensor_credential",
            ondelete="RESTRICT",
        ),
        CheckConstraint("source_type = 'fixture'", name="fixture_only"),
        CheckConstraint("provenance = 'hand_authored_synthetic'", name="synthetic_only"),
        CheckConstraint("fixture_id ~ '^[A-Za-z0-9_.:-]{1,128}$'", name="fixture_id_format"),
        CheckConstraint(
            "manifest_sha256 ~ '^[a-f0-9]{64}$' AND content_sha256 ~ '^[a-f0-9]{64}$'",
            name="digest_format",
        ),
        CheckConstraint("record_count BETWEEN 1 AND 10000", name="record_count_bound"),
        CheckConstraint("synthetic_end_at >= synthetic_start_at", name="synthetic_interval"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    sensor_id: Mapped[UUID]
    capture_segment_id: Mapped[UUID]
    created_credential_id: Mapped[UUID]
    fixture_id: Mapped[str] = mapped_column(String(128))
    simulation_run_id: Mapped[UUID | None] = mapped_column(nullable=True)
    source_type: Mapped[str] = mapped_column(String(16))
    provenance: Mapped[str] = mapped_column(String(32))
    manifest_sha256: Mapped[str] = mapped_column(String(64))
    content_sha256: Mapped[str] = mapped_column(String(64))
    record_count: Mapped[int] = mapped_column(Integer)
    synthetic_start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    synthetic_end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
