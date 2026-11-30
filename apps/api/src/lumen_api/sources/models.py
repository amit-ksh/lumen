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

from lumen_api.db import Base


class SourceSession(Base):
    __tablename__ = "source_sessions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_source_sessions_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "sensor_id", "id", name="uq_source_sessions_tenant_sensor_id"
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            "record_count",
            "synthetic_start_at",
            "synthetic_end_at",
            name="uq_source_sessions_completion_facts",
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
        CheckConstraint("source_type IN ('fixture', 'zeek')", name="source_type_allowed"),
        CheckConstraint(
            "provenance IN ('hand_authored_synthetic', 'reviewed_synthetic_pcap', 'qnx_lab_tap')",
            name="provenance_allowed",
        ),
        CheckConstraint(
            "(source_type = 'fixture' AND provenance = 'hand_authored_synthetic' "
            "AND pcap_sha256 IS NULL AND zeek_runtime_digest IS NULL "
            "AND tap_packet_count IS NULL AND tap_payload_bytes IS NULL) OR "
            "(source_type = 'zeek' AND provenance = 'reviewed_synthetic_pcap' "
            "AND pcap_sha256 IS NOT NULL AND pcap_sha256 ~ '^[a-f0-9]{64}$' "
            "AND zeek_runtime_digest IS NOT NULL AND zeek_runtime_digest ~ '^[a-f0-9]{64}$' "
            "AND tap_packet_count IS NULL AND tap_payload_bytes IS NULL) OR "
            "(source_type = 'zeek' AND provenance = 'qnx_lab_tap' "
            "AND pcap_sha256 IS NOT NULL AND pcap_sha256 ~ '^[a-f0-9]{64}$' "
            "AND zeek_runtime_digest IS NOT NULL AND zeek_runtime_digest ~ '^[a-f0-9]{64}$' "
            "AND tap_packet_count IS NOT NULL AND tap_packet_count >= 1 "
            "AND tap_payload_bytes IS NOT NULL AND tap_payload_bytes = 0)",
            name="provenance_binding",
        ),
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
    pcap_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    zeek_runtime_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tap_packet_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tap_payload_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    record_count: Mapped[int] = mapped_column(Integer)
    synthetic_start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    synthetic_end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SourceCompletion(Base):
    __tablename__ = "source_completions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "source_session_id", name="uq_completions_source"),
        UniqueConstraint("tenant_id", "id", "source_session_id", name="uq_completions_job_binding"),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "source_session_id"],
            ["source_sessions.tenant_id", "source_sessions.sensor_id", "source_sessions.id"],
            name="fk_completions_source",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "source_session_id",
                "accepted_count",
                "synthetic_start_at",
                "watermark_at",
            ],
            [
                "source_sessions.tenant_id",
                "source_sessions.id",
                "source_sessions.record_count",
                "source_sessions.synthetic_start_at",
                "source_sessions.synthetic_end_at",
            ],
            name="fk_completions_manifest_facts",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "completed_credential_id"],
            [
                "sensor_credentials.tenant_id",
                "sensor_credentials.sensor_id",
                "sensor_credentials.id",
            ],
            name="fk_completions_credential",
            ondelete="RESTRICT",
        ),
        CheckConstraint("schema_version = 1 AND digest_version = 1", name="versions"),
        CheckConstraint("accepted_count BETWEEN 1 AND 10000", name="count_bound"),
        CheckConstraint("facts_sha256 ~ '^[a-f0-9]{64}$'", name="facts_digest"),
        CheckConstraint(
            "clock_basis IN ('registered_fixture', 'zeek_ts')", name="clock_basis_allowed"
        ),
        CheckConstraint("watermark_at >= synthetic_start_at", name="source_interval"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    sensor_id: Mapped[UUID]
    source_session_id: Mapped[UUID]
    completed_credential_id: Mapped[UUID]
    completion_key: Mapped[UUID]
    schema_version: Mapped[int] = mapped_column(Integer)
    digest_version: Mapped[int] = mapped_column(Integer)
    accepted_count: Mapped[int] = mapped_column(Integer)
    facts_sha256: Mapped[str] = mapped_column(String(64))
    clock_basis: Mapped[str] = mapped_column(String(24))
    synthetic_start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    watermark_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
