from datetime import datetime
from decimal import Decimal
from ipaddress import IPv4Address, IPv6Address
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base
from mediguard_api.detection.leases import LeaseFields, lease_checks


class NetworkEvent(Base):
    __tablename__ = "network_events"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "id", "source_session_id", "device_id", name="uq_events_window_binding"
        ),
        Index(
            "ix_events_failure_window",
            "tenant_id",
            "source_session_id",
            "device_id",
            "responder_ip",
            "responder_port",
            "transport",
            "observed_at",
        ),
        UniqueConstraint("tenant_id", "id", "source_session_id", name="uq_events_source_id"),
        UniqueConstraint("tenant_id", "id", "capture_segment_id", name="uq_events_segment_id"),
        UniqueConstraint("tenant_id", "id", "device_id", name="uq_events_device_binding"),
        UniqueConstraint("tenant_id", "event_fingerprint", name="uq_events_fingerprint"),
        UniqueConstraint(
            "tenant_id",
            "sensor_id",
            "source_session_id",
            "stable_record_key",
            name="uq_events_stable_key",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "source_session_id", "capture_segment_id", "fixture_id"],
            [
                "source_sessions.tenant_id",
                "source_sessions.sensor_id",
                "source_sessions.id",
                "source_sessions.capture_segment_id",
                "source_sessions.fixture_id",
            ],
            name="fk_events_source_binding",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "accepted_credential_id"],
            [
                "sensor_credentials.tenant_id",
                "sensor_credentials.sensor_id",
                "sensor_credentials.id",
            ],
            name="fk_events_credential",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "mapping_id", "device_id", "capture_segment_id"],
            [
                "device_mappings.tenant_id",
                "device_mappings.id",
                "device_mappings.device_id",
                "device_mappings.capture_segment_id",
            ],
            name="fk_events_mapping",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "mapping_revision_id", "mapping_id"],
            ["mapping_revisions.tenant_id", "mapping_revisions.id", "mapping_revisions.mapping_id"],
            name="fk_events_mapping_revision",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "baseline_id", "device_id", "capture_segment_id"],
            [
                "baselines.tenant_id",
                "baselines.id",
                "baselines.device_id",
                "baselines.capture_segment_id",
            ],
            name="fk_events_baseline",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "baseline_revision_id", "baseline_id"],
            [
                "baseline_revisions.tenant_id",
                "baseline_revisions.id",
                "baseline_revisions.baseline_id",
            ],
            name="fk_events_baseline_revision",
            ondelete="RESTRICT",
        ),
        CheckConstraint("schema_version = 1 AND fingerprint_version = 1", name="versions"),
        CheckConstraint("source_type = 'fixture'", name="fixture_only"),
        CheckConstraint("clock_basis = 'registered_fixture'", name="fixture_clock"),
        CheckConstraint("stable_record_key ~ '^[A-Za-z0-9_.:-]{1,128}$'", name="stable_key"),
        CheckConstraint("source_event_id ~ '^[A-Za-z0-9]{1,128}$'", name="source_key"),
        CheckConstraint(
            "event_fingerprint ~ '^[a-f0-9]{64}$' AND record_hash ~ '^[a-f0-9]{64}$'",
            name="digests",
        ),
        CheckConstraint(
            "origin_port BETWEEN 0 AND 65535 AND responder_port BETWEEN 0 AND 65535", name="ports"
        ),
        CheckConstraint("transport IN ('tcp','udp','icmp','unknown')", name="transport"),
        CheckConstraint("service IS NULL", name="no_application_service"),
        CheckConstraint(
            "connection_state IS NULL OR connection_state ~ '^[A-Z0-9]{1,8}$'",
            name="connection_state",
        ),
        CheckConstraint("history IS NULL OR history ~ '^[A-Za-z0-9^_-]{1,128}$'", name="history"),
        CheckConstraint("ip_proto IS NULL OR ip_proto BETWEEN 0 AND 255", name="ip_proto"),
        CheckConstraint("time_quality IN ('normal','skew_suspected')", name="time_quality"),
        CheckConstraint(
            "duration_ms IS NULL OR (duration_ms >= 0 AND duration_ms <= 31536000000)",
            name="duration",
        ),
        CheckConstraint(
            "masklen(origin_ip) = CASE family(origin_ip) WHEN 4 THEN 32 ELSE 128 END "
            "AND masklen(responder_ip) = CASE family(responder_ip) WHEN 4 THEN 32 ELSE 128 END",
            name="host_addresses",
        ),
        CheckConstraint(
            "identity_status IN ('resolved','unknown','ambiguous')", name="identity_status"
        ),
        CheckConstraint(
            "identity_confidence IN ('high','medium','low','unknown')", name="identity_confidence"
        ),
        CheckConstraint(
            "(identity_status = 'resolved' AND device_id IS NOT NULL AND mapping_id IS NOT NULL "
            "AND mapping_revision_id IS NOT NULL AND identity_method = 'static_ip') OR "
            "(identity_status <> 'resolved' AND device_id IS NULL AND mapping_id IS NULL "
            "AND mapping_revision_id IS NULL AND identity_method = 'unresolved' "
            "AND identity_confidence = 'unknown' AND baseline_id IS NULL "
            "AND baseline_revision_id IS NULL)",
            name="identity_binding",
        ),
        CheckConstraint(
            "baseline_reason IN ('active','missing','not_yet_effective','retired','expired',"
            "'inventory_archived','identity_unresolved')",
            name="baseline_reason",
        ),
        CheckConstraint(
            "baseline_revision_id IS NULL OR baseline_id IS NOT NULL", name="baseline_parent"
        ),
        CheckConstraint(
            "baseline_reason <> 'active' OR baseline_revision_id IS NOT NULL",
            name="active_baseline",
        ),
        CheckConstraint(
            "(identity_status = 'resolved' AND baseline_reason <> 'identity_unresolved') OR "
            "(identity_status <> 'resolved' AND baseline_reason = 'identity_unresolved')",
            name="baseline_identity_reason",
        ),
        CheckConstraint(
            "(identity_status = 'resolved' AND candidate_count_lower_bound = 1 "
            "AND NOT candidates_truncated) "
            "OR (identity_status = 'unknown' AND candidate_count_lower_bound = 0 "
            "AND NOT candidates_truncated) "
            "OR (identity_status = 'ambiguous' AND candidate_count_lower_bound BETWEEN 2 AND 101 "
            "AND candidates_truncated = (candidate_count_lower_bound = 101))",
            name="candidate_bounds",
        ),
        *(
            CheckConstraint(f"{name} IS NULL OR {name} >= 0", name=f"{name}_nonnegative")
            for name in (
                "origin_bytes",
                "response_bytes",
                "origin_packets",
                "response_packets",
                "origin_ip_bytes",
                "response_ip_bytes",
                "missed_bytes",
            )
        ),
        Index("ix_events_tenant_source", "tenant_id", "source_session_id", "id"),
        Index("ix_events_tenant_observed", "tenant_id", "observed_at", "id"),
        Index("ix_events_tenant_device_time", "tenant_id", "device_id", "observed_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    sensor_id: Mapped[UUID]
    source_session_id: Mapped[UUID]
    capture_segment_id: Mapped[UUID]
    accepted_credential_id: Mapped[UUID]
    schema_version: Mapped[int] = mapped_column(Integer)
    fingerprint_version: Mapped[int] = mapped_column(Integer)
    source_type: Mapped[str] = mapped_column(String(16))
    clock_basis: Mapped[str] = mapped_column(String(24))
    fixture_id: Mapped[str] = mapped_column(String(128))
    source_event_id: Mapped[str] = mapped_column(String(128))
    stable_record_key: Mapped[str] = mapped_column(String(128))
    event_fingerprint: Mapped[str] = mapped_column(String(64))
    record_hash: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    snapshot_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    time_quality: Mapped[str] = mapped_column(String(16))
    origin_ip: Mapped[IPv4Address | IPv6Address] = mapped_column(INET)
    responder_ip: Mapped[IPv4Address | IPv6Address] = mapped_column(INET)
    origin_port: Mapped[int] = mapped_column(Integer)
    responder_port: Mapped[int] = mapped_column(Integer)
    transport: Mapped[str] = mapped_column(String(7))
    service: Mapped[str | None] = mapped_column(String(128))
    connection_state: Mapped[str | None] = mapped_column(String(8))
    duration_ms: Mapped[Decimal | None] = mapped_column(Numeric(asdecimal=True))
    origin_bytes: Mapped[int | None] = mapped_column(BigInteger)
    response_bytes: Mapped[int | None] = mapped_column(BigInteger)
    origin_packets: Mapped[int | None] = mapped_column(BigInteger)
    response_packets: Mapped[int | None] = mapped_column(BigInteger)
    origin_ip_bytes: Mapped[int | None] = mapped_column(BigInteger)
    response_ip_bytes: Mapped[int | None] = mapped_column(BigInteger)
    missed_bytes: Mapped[int | None] = mapped_column(BigInteger)
    history: Mapped[str | None] = mapped_column(String(128))
    local_orig: Mapped[bool | None] = mapped_column(Boolean)
    local_resp: Mapped[bool | None] = mapped_column(Boolean)
    ip_proto: Mapped[int | None] = mapped_column(Integer)
    identity_status: Mapped[str] = mapped_column(String(9))
    device_id: Mapped[UUID | None]
    mapping_id: Mapped[UUID | None]
    mapping_revision_id: Mapped[UUID | None]
    identity_method: Mapped[str] = mapped_column(String(16))
    identity_confidence: Mapped[str] = mapped_column(String(7))
    candidate_count_lower_bound: Mapped[int] = mapped_column(Integer)
    candidates_truncated: Mapped[bool] = mapped_column(Boolean)
    baseline_id: Mapped[UUID | None]
    baseline_revision_id: Mapped[UUID | None]
    baseline_reason: Mapped[str] = mapped_column(String(24))


class EventIdentityCandidate(Base):
    __tablename__ = "event_identity_candidates"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "event_id", "capture_segment_id"],
            ["network_events.tenant_id", "network_events.id", "network_events.capture_segment_id"],
            name="fk_candidates_event",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "mapping_id", "capture_segment_id"],
            [
                "device_mappings.tenant_id",
                "device_mappings.id",
                "device_mappings.capture_segment_id",
            ],
            name="fk_candidates_mapping",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "mapping_revision_id", "mapping_id"],
            ["mapping_revisions.tenant_id", "mapping_revisions.id", "mapping_revisions.mapping_id"],
            name="fk_candidates_revision",
            ondelete="RESTRICT",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    mapping_revision_id: Mapped[UUID] = mapped_column(primary_key=True)
    mapping_id: Mapped[UUID]
    capture_segment_id: Mapped[UUID]


class IngestBatch(Base):
    __tablename__ = "ingest_batches"
    __table_args__ = (
        Index("ix_batches_source_received", "tenant_id", "source_session_id", "received_at"),
        UniqueConstraint("tenant_id", "id", "source_session_id", name="uq_batches_source_id"),
        UniqueConstraint(
            "tenant_id", "sensor_id", "source_session_id", "batch_key", name="uq_batches_retry_key"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "source_session_id"],
            ["source_sessions.tenant_id", "source_sessions.sensor_id", "source_sessions.id"],
            name="fk_batches_source",
            ondelete="RESTRICT",
        ),
        CheckConstraint("input_count BETWEEN 1 AND 500", name="input_bound"),
        CheckConstraint("request_hash ~ '^[a-f0-9]{64}$'", name="request_hash"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    sensor_id: Mapped[UUID]
    source_session_id: Mapped[UUID]
    batch_key: Mapped[UUID]
    request_hash: Mapped[str] = mapped_column(String(64))
    input_count: Mapped[int] = mapped_column(Integer)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IngestResult(Base):
    __tablename__ = "ingest_results"
    __table_args__ = (
        Index("ix_results_source", "tenant_id", "source_session_id", "batch_id", "index"),
        ForeignKeyConstraint(
            ["tenant_id", "batch_id", "source_session_id"],
            ["ingest_batches.tenant_id", "ingest_batches.id", "ingest_batches.source_session_id"],
            name="fk_results_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "event_id", "source_session_id"],
            ["network_events.tenant_id", "network_events.id", "network_events.source_session_id"],
            name="fk_results_event",
            ondelete="RESTRICT",
        ),
        CheckConstraint("index BETWEEN 0 AND 499", name="index_bound"),
        CheckConstraint(
            "(outcome IN ('accepted','duplicate') AND code = 'ok' AND event_id IS NOT NULL) "
            "OR (outcome = 'rejected' AND code IN ('invalid_connection','line_too_large',"
            "'duplicate_json_key','nonfinite_number','expected_object','unreviewed_record',"
            "'record_conflict','source_completed') AND event_id IS NULL)",
            name="outcome_shape",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    batch_id: Mapped[UUID] = mapped_column(primary_key=True)
    index: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_session_id: Mapped[UUID]
    outcome: Mapped[str] = mapped_column(String(9))
    code: Mapped[str] = mapped_column(String(24))
    event_id: Mapped[UUID | None]


class EvaluationJob(LeaseFields, Base):
    __tablename__ = "evaluation_jobs"
    __table_args__ = (
        Index("ix_jobs_source", "tenant_id", "source_session_id", "id"),
        UniqueConstraint("tenant_id", "id", "source_session_id", name="uq_jobs_source_binding"),
        UniqueConstraint(
            "tenant_id", "id", "source_session_id", "event_id", name="uq_jobs_event_binding"
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            "source_session_id",
            "completion_id",
            name="uq_jobs_completion_binding",
        ),
        UniqueConstraint("tenant_id", "event_id", name="uq_jobs_event"),
        UniqueConstraint("tenant_id", "completion_id", name="uq_jobs_completion"),
        ForeignKeyConstraint(
            ["tenant_id", "source_session_id"],
            ["source_sessions.tenant_id", "source_sessions.id"],
            name="fk_jobs_source",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "completion_id", "source_session_id"],
            [
                "source_completions.tenant_id",
                "source_completions.id",
                "source_completions.source_session_id",
            ],
            name="fk_jobs_completion",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "event_id", "source_session_id"],
            ["network_events.tenant_id", "network_events.id", "network_events.source_session_id"],
            name="fk_jobs_event",
            ondelete="RESTRICT",
        ),
        *lease_checks("dispatched"),
        CheckConstraint(
            "(kind = 'event_ingested' AND event_id IS NOT NULL AND completion_id IS NULL) OR "
            "(kind = 'source_completed' AND event_id IS NULL AND completion_id IS NOT NULL)",
            name="kind_binding",
        ),
        Index("ix_jobs_pending", "state", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    event_id: Mapped[UUID | None]
    completion_id: Mapped[UUID | None]
    kind: Mapped[str] = mapped_column(String(16))
    source_session_id: Mapped[UUID]
    state: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
