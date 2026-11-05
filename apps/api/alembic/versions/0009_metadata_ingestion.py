"""Durable reviewed metadata batches and pending evaluation jobs."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009_metadata_ingestion"
down_revision = "0008_source_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing parents need their composite keys before dependent event FKs.
    op.create_unique_constraint(
        "uq_baseline_revisions_parent_binding",
        "baseline_revisions",
        ["tenant_id", "id", "baseline_id"],
    )
    op.create_unique_constraint(
        "uq_baselines_event_binding",
        "baselines",
        ["tenant_id", "id", "device_id", "capture_segment_id"],
    )
    op.create_unique_constraint(
        "uq_device_mappings_candidate_binding",
        "device_mappings",
        ["tenant_id", "id", "capture_segment_id"],
    )
    op.create_unique_constraint(
        "uq_device_mappings_event_binding",
        "device_mappings",
        ["tenant_id", "id", "device_id", "capture_segment_id"],
    )
    op.create_unique_constraint(
        "uq_mapping_revisions_parent_binding",
        "mapping_revisions",
        ["tenant_id", "id", "mapping_id"],
    )
    op.create_unique_constraint(
        "uq_source_sessions_event_binding",
        "source_sessions",
        ["tenant_id", "sensor_id", "id", "capture_segment_id", "fixture_id"],
    )
    op.create_table(
        "ingest_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("sensor_id", sa.Uuid(), nullable=False),
        sa.Column("source_session_id", sa.Uuid(), nullable=False),
        sa.Column("batch_key", sa.Uuid(), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("input_count", sa.Integer(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "request_hash ~ '^[a-f0-9]{64}$'", name=op.f("ck_ingest_batches_request_hash")
        ),
        sa.CheckConstraint(
            "input_count BETWEEN 1 AND 500", name=op.f("ck_ingest_batches_input_bound")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "source_session_id"],
            ["source_sessions.tenant_id", "source_sessions.sensor_id", "source_sessions.id"],
            name="fk_batches_source",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_ingest_batches_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ingest_batches")),
        sa.UniqueConstraint("tenant_id", "id", "source_session_id", name="uq_batches_source_id"),
        sa.UniqueConstraint(
            "tenant_id", "sensor_id", "source_session_id", "batch_key", name="uq_batches_retry_key"
        ),
    )
    op.create_table(
        "network_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("sensor_id", sa.Uuid(), nullable=False),
        sa.Column("source_session_id", sa.Uuid(), nullable=False),
        sa.Column("capture_segment_id", sa.Uuid(), nullable=False),
        sa.Column("accepted_credential_id", sa.Uuid(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("fingerprint_version", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("fixture_id", sa.String(length=128), nullable=False),
        sa.Column("source_event_id", sa.String(length=128), nullable=False),
        sa.Column("stable_record_key", sa.String(length=128), nullable=False),
        sa.Column("event_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("record_hash", sa.String(length=64), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("time_quality", sa.String(length=16), nullable=False),
        sa.Column("origin_ip", postgresql.INET(), nullable=False),
        sa.Column("responder_ip", postgresql.INET(), nullable=False),
        sa.Column("origin_port", sa.Integer(), nullable=False),
        sa.Column("responder_port", sa.Integer(), nullable=False),
        sa.Column("transport", sa.String(length=7), nullable=False),
        sa.Column("service", sa.String(length=128), nullable=True),
        sa.Column("connection_state", sa.String(length=8), nullable=True),
        sa.Column("duration_ms", sa.Numeric(), nullable=True),
        sa.Column("origin_bytes", sa.BigInteger(), nullable=True),
        sa.Column("response_bytes", sa.BigInteger(), nullable=True),
        sa.Column("origin_packets", sa.BigInteger(), nullable=True),
        sa.Column("response_packets", sa.BigInteger(), nullable=True),
        sa.Column("origin_ip_bytes", sa.BigInteger(), nullable=True),
        sa.Column("response_ip_bytes", sa.BigInteger(), nullable=True),
        sa.Column("missed_bytes", sa.BigInteger(), nullable=True),
        sa.Column("history", sa.String(length=128), nullable=True),
        sa.Column("local_orig", sa.Boolean(), nullable=True),
        sa.Column("local_resp", sa.Boolean(), nullable=True),
        sa.Column("ip_proto", sa.Integer(), nullable=True),
        sa.Column("identity_status", sa.String(length=9), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("mapping_id", sa.Uuid(), nullable=True),
        sa.Column("mapping_revision_id", sa.Uuid(), nullable=True),
        sa.Column("identity_method", sa.String(length=16), nullable=False),
        sa.Column("identity_confidence", sa.String(length=7), nullable=False),
        sa.Column("candidate_count_lower_bound", sa.Integer(), nullable=False),
        sa.Column("candidates_truncated", sa.Boolean(), nullable=False),
        sa.Column("baseline_id", sa.Uuid(), nullable=True),
        sa.Column("baseline_revision_id", sa.Uuid(), nullable=True),
        sa.Column("baseline_reason", sa.String(length=24), nullable=False),
        sa.CheckConstraint(
            "(identity_status = 'resolved' AND baseline_reason <> "
            "'identity_unresolved') OR (identity_status <> 'resolved' AND "
            "baseline_reason = 'identity_unresolved')",
            name=op.f("ck_network_events_baseline_identity_reason"),
        ),
        sa.CheckConstraint(
            "(identity_status = 'resolved' AND candidate_count_lower_bound = 1 AND NOT "
            "candidates_truncated) OR (identity_status = 'unknown' AND "
            "candidate_count_lower_bound = 0 AND NOT candidates_truncated) OR "
            "(identity_status = 'ambiguous' AND candidate_count_lower_bound BETWEEN 2 "
            "AND 101 AND candidates_truncated = (candidate_count_lower_bound = 101))",
            name=op.f("ck_network_events_candidate_bounds"),
        ),
        sa.CheckConstraint(
            "(identity_status = 'resolved' AND device_id IS NOT NULL AND mapping_id IS "
            "NOT NULL AND mapping_revision_id IS NOT NULL AND identity_method = "
            "'static_ip') OR (identity_status <> 'resolved' AND device_id IS NULL AND "
            "mapping_id IS NULL AND mapping_revision_id IS NULL AND identity_method = "
            "'unresolved' AND identity_confidence = 'unknown' AND baseline_id IS NULL "
            "AND baseline_revision_id IS NULL)",
            name=op.f("ck_network_events_identity_binding"),
        ),
        sa.CheckConstraint(
            "baseline_reason <> 'active' OR baseline_revision_id IS NOT NULL",
            name=op.f("ck_network_events_active_baseline"),
        ),
        sa.CheckConstraint(
            "baseline_reason IN ('active','missing','not_yet_effective','retired',"
            "'expired','inventory_archived','identity_unresolved')",
            name=op.f("ck_network_events_baseline_reason"),
        ),
        sa.CheckConstraint(
            "connection_state IS NULL OR connection_state ~ '^[A-Z0-9]{1,8}$'",
            name=op.f("ck_network_events_connection_state"),
        ),
        sa.CheckConstraint(
            "event_fingerprint ~ '^[a-f0-9]{64}$' AND record_hash ~ '^[a-f0-9]{64}$'",
            name=op.f("ck_network_events_digests"),
        ),
        sa.CheckConstraint(
            "history IS NULL OR history ~ '^[A-Za-z0-9^_-]{1,128}$'",
            name=op.f("ck_network_events_history"),
        ),
        sa.CheckConstraint(
            "identity_confidence IN ('high','medium','low','unknown')",
            name=op.f("ck_network_events_identity_confidence"),
        ),
        sa.CheckConstraint(
            "identity_status IN ('resolved','unknown','ambiguous')",
            name=op.f("ck_network_events_identity_status"),
        ),
        sa.CheckConstraint(
            "source_event_id ~ '^[A-Za-z0-9]{1,128}$'", name=op.f("ck_network_events_source_key")
        ),
        sa.CheckConstraint("source_type = 'fixture'", name=op.f("ck_network_events_fixture_only")),
        sa.CheckConstraint(
            "stable_record_key ~ '^[A-Za-z0-9_.:-]{1,128}$'",
            name=op.f("ck_network_events_stable_key"),
        ),
        sa.CheckConstraint(
            "time_quality IN ('normal','skew_suspected')",
            name=op.f("ck_network_events_time_quality"),
        ),
        sa.CheckConstraint(
            "transport IN ('tcp','udp','icmp','unknown')", name=op.f("ck_network_events_transport")
        ),
        sa.CheckConstraint(
            "baseline_revision_id IS NULL OR baseline_id IS NOT NULL",
            name=op.f("ck_network_events_baseline_parent"),
        ),
        sa.CheckConstraint(
            "duration_ms IS NULL OR (duration_ms >= 0 AND duration_ms <= 31536000000)",
            name=op.f("ck_network_events_duration"),
        ),
        sa.CheckConstraint(
            "ip_proto IS NULL OR ip_proto BETWEEN 0 AND 255",
            name=op.f("ck_network_events_ip_proto"),
        ),
        sa.CheckConstraint(
            "masklen(origin_ip) = CASE family(origin_ip) WHEN 4 THEN 32 ELSE 128 END "
            "AND masklen(responder_ip) = CASE family(responder_ip) WHEN 4 THEN 32 ELSE "
            "128 END",
            name=op.f("ck_network_events_host_addresses"),
        ),
        sa.CheckConstraint(
            "missed_bytes IS NULL OR missed_bytes >= 0",
            name=op.f("ck_network_events_missed_bytes_nonnegative"),
        ),
        sa.CheckConstraint(
            "origin_bytes IS NULL OR origin_bytes >= 0",
            name=op.f("ck_network_events_origin_bytes_nonnegative"),
        ),
        sa.CheckConstraint(
            "origin_ip_bytes IS NULL OR origin_ip_bytes >= 0",
            name=op.f("ck_network_events_origin_ip_bytes_nonnegative"),
        ),
        sa.CheckConstraint(
            "origin_packets IS NULL OR origin_packets >= 0",
            name=op.f("ck_network_events_origin_packets_nonnegative"),
        ),
        sa.CheckConstraint(
            "origin_port BETWEEN 0 AND 65535 AND responder_port BETWEEN 0 AND 65535",
            name=op.f("ck_network_events_ports"),
        ),
        sa.CheckConstraint(
            "response_bytes IS NULL OR response_bytes >= 0",
            name=op.f("ck_network_events_response_bytes_nonnegative"),
        ),
        sa.CheckConstraint(
            "response_ip_bytes IS NULL OR response_ip_bytes >= 0",
            name=op.f("ck_network_events_response_ip_bytes_nonnegative"),
        ),
        sa.CheckConstraint(
            "response_packets IS NULL OR response_packets >= 0",
            name=op.f("ck_network_events_response_packets_nonnegative"),
        ),
        sa.CheckConstraint(
            "schema_version = 1 AND fingerprint_version = 1",
            name=op.f("ck_network_events_versions"),
        ),
        sa.CheckConstraint(
            "service IS NULL", name=op.f("ck_network_events_no_application_service")
        ),
        sa.ForeignKeyConstraint(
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
        sa.ForeignKeyConstraint(
            ["tenant_id", "baseline_revision_id", "baseline_id"],
            [
                "baseline_revisions.tenant_id",
                "baseline_revisions.id",
                "baseline_revisions.baseline_id",
            ],
            name="fk_events_baseline_revision",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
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
        sa.ForeignKeyConstraint(
            ["tenant_id", "mapping_revision_id", "mapping_id"],
            ["mapping_revisions.tenant_id", "mapping_revisions.id", "mapping_revisions.mapping_id"],
            name="fk_events_mapping_revision",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "accepted_credential_id"],
            [
                "sensor_credentials.tenant_id",
                "sensor_credentials.sensor_id",
                "sensor_credentials.id",
            ],
            name="fk_events_credential",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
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
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_network_events_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_network_events")),
        sa.UniqueConstraint("tenant_id", "event_fingerprint", name="uq_events_fingerprint"),
        sa.UniqueConstraint("tenant_id", "id", "capture_segment_id", name="uq_events_segment_id"),
        sa.UniqueConstraint("tenant_id", "id", "source_session_id", name="uq_events_source_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "sensor_id",
            "source_session_id",
            "stable_record_key",
            name="uq_events_stable_key",
        ),
    )
    op.create_index(
        "ix_events_tenant_device_time",
        "network_events",
        ["tenant_id", "device_id", "observed_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_events_tenant_source",
        "network_events",
        ["tenant_id", "source_session_id", "id"],
        unique=False,
    )
    op.create_table(
        "evaluation_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("source_session_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("state = 'pending'", name=op.f("ck_evaluation_jobs_pending_only")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "event_id", "source_session_id"],
            ["network_events.tenant_id", "network_events.id", "network_events.source_session_id"],
            name="fk_jobs_event",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_evaluation_jobs_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_jobs")),
        sa.UniqueConstraint("tenant_id", "event_id", name="uq_jobs_event"),
    )
    op.create_index(
        "ix_jobs_pending", "evaluation_jobs", ["state", "created_at", "id"], unique=False
    )
    op.create_table(
        "event_identity_candidates",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("mapping_revision_id", sa.Uuid(), nullable=False),
        sa.Column("mapping_id", sa.Uuid(), nullable=False),
        sa.Column("capture_segment_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "event_id", "capture_segment_id"],
            ["network_events.tenant_id", "network_events.id", "network_events.capture_segment_id"],
            name="fk_candidates_event",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "mapping_id", "capture_segment_id"],
            [
                "device_mappings.tenant_id",
                "device_mappings.id",
                "device_mappings.capture_segment_id",
            ],
            name="fk_candidates_mapping",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "mapping_revision_id", "mapping_id"],
            ["mapping_revisions.tenant_id", "mapping_revisions.id", "mapping_revisions.mapping_id"],
            name="fk_candidates_revision",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id",
            "event_id",
            "mapping_revision_id",
            name=op.f("pk_event_identity_candidates"),
        ),
    )
    op.create_table(
        "ingest_results",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("index", sa.Integer(), nullable=False),
        sa.Column("source_session_id", sa.Uuid(), nullable=False),
        sa.Column("outcome", sa.String(length=9), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "(outcome IN ('accepted','duplicate') AND code = 'ok' AND event_id IS NOT "
            "NULL) OR (outcome = 'rejected' AND code IN ('invalid_connection',"
            "'line_too_large','duplicate_json_key','nonfinite_number','expected_object',"
            "'unreviewed_record','record_conflict') AND event_id IS NULL)",
            name=op.f("ck_ingest_results_outcome_shape"),
        ),
        sa.CheckConstraint("index BETWEEN 0 AND 499", name=op.f("ck_ingest_results_index_bound")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "batch_id", "source_session_id"],
            ["ingest_batches.tenant_id", "ingest_batches.id", "ingest_batches.source_session_id"],
            name="fk_results_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "event_id", "source_session_id"],
            ["network_events.tenant_id", "network_events.id", "network_events.source_session_id"],
            name="fk_results_event",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "batch_id", "index", name=op.f("pk_ingest_results")),
    )


def downgrade() -> None:
    # Drop dependent tables before removing the additive parent keys.
    op.drop_table("ingest_results")
    op.drop_table("event_identity_candidates")
    op.drop_index("ix_jobs_pending", table_name="evaluation_jobs")
    op.drop_table("evaluation_jobs")
    op.drop_index("ix_events_tenant_source", table_name="network_events")
    op.drop_index("ix_events_tenant_device_time", table_name="network_events")
    op.drop_table("network_events")
    op.drop_table("ingest_batches")
    op.drop_constraint("uq_source_sessions_event_binding", "source_sessions", type_="unique")
    op.drop_constraint("uq_mapping_revisions_parent_binding", "mapping_revisions", type_="unique")
    op.drop_constraint("uq_device_mappings_event_binding", "device_mappings", type_="unique")
    op.drop_constraint("uq_device_mappings_candidate_binding", "device_mappings", type_="unique")
    op.drop_constraint("uq_baselines_event_binding", "baselines", type_="unique")
    op.drop_constraint("uq_baseline_revisions_parent_binding", "baseline_revisions", type_="unique")
