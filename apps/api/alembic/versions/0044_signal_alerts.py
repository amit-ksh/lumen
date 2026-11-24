"""Unified signal alert family and the DNS-001 move into it (ADR-0060)."""

import hashlib
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0044_signal_alerts"
down_revision = "0043_dns_observations"
branch_labels = None
depends_on = None

# Frozen copy of the DNS-001 v1 specification (digest c3e8a7b4...). Migrations never import code.
DNS_SPEC = {
    "rule_id": "DNS-001",
    "version": 1,
    "predicate": "query_suffix_not_in_active_approved_domain_snapshot",
    "identity": "unambiguous_high_static",
    "active_baseline_required": True,
    "domain_snapshot_required": True,
    "normalization": "lowercase_idna_trailing_dot_stripped",
    "match": "label_boundary_suffix",
    "severity": "low",
    "evidence_confidence": "high",
    "grouping_seconds": 300,
    "grouping_key": "device_bucket",
    "input": "synthetic_reserved_names_only",
}
CLASSIFICATION = (
    "(rule_id = 'DNS-001' AND rule_version = 1 AND family = 'dns' AND subject_kind = 'device' "
    "AND severity = 'low' AND evidence_confidence = 'high' AND identity_confidence = 'high')"
)
SUBJECT_SHAPE = (
    "(subject_kind = 'device' AND device_id IS NOT NULL AND capture_segment_id IS NULL "
    "AND subject_ip IS NULL) OR (subject_kind = 'segment_address' AND device_id IS NULL "
    "AND capture_segment_id IS NOT NULL AND subject_ip IS NOT NULL)"
)
SEVERITY_SHAPE = (
    "severity IN ('low','medium') AND evidence_confidence IN ('high','medium') "
    "AND identity_confidence IN ('high','medium','low','unknown')"
)
RESOLUTION_SHAPE = (
    "(status = 'resolved' AND resolved_at IS NOT NULL AND resolution_reason IS NOT NULL "
    "AND length(trim(resolution_reason)) BETWEEN 10 AND 500) OR "
    "(status <> 'resolved' AND resolved_at IS NULL AND resolution_reason IS NULL)"
)
EVIDENCE_REF = (
    "evidence_kind = 'dns_observation' AND dns_observation_id IS NOT NULL AND device_id IS NOT NULL"
)
KNOWN_RULES = "'NET-001','NET-002','NET-003','NET-004','SYS-001'"
HANDLE_CHECK = "ck_investigation_handles_typed_parent"
ALERT_CHECK = "ck_manual_incident_alerts_typed_alert"
HANDLE_BEFORE = (
    "(kind='network' AND network_id=id AND network_id IS NOT NULL "
    "AND sensor_id IS NULL AND manual_id IS NULL) OR (kind='sensor' "
    "AND sensor_id=id AND sensor_id IS NOT NULL AND network_id IS "
    "NULL AND manual_id IS NULL) OR (kind='manual' AND manual_id=id "
    "AND manual_id IS NOT NULL AND network_id IS NULL AND sensor_id "
    "IS NULL)"
)
HANDLE_AFTER = (
    "(kind='network' AND network_id=id AND network_id IS NOT NULL AND "
    "sensor_id IS NULL AND manual_id IS NULL AND signal_id IS NULL) OR "
    "(kind='sensor' AND sensor_id=id AND sensor_id IS NOT NULL AND network_id IS NULL "
    "AND manual_id IS NULL AND signal_id IS NULL) OR "
    "(kind='manual' AND manual_id=id AND manual_id IS NOT NULL AND network_id IS NULL "
    "AND sensor_id IS NULL AND signal_id IS NULL) OR "
    "(kind='signal' AND signal_id=id AND signal_id IS NOT NULL AND network_id IS NULL "
    "AND sensor_id IS NULL AND manual_id IS NULL)"
)
ALERT_BEFORE = (
    "(kind='network' AND network_id=alert_id AND network_id IS NOT NULL AND "
    "sensor_id IS NULL) OR (kind='sensor' AND sensor_id=alert_id AND "
    "sensor_id IS NOT NULL AND network_id IS NULL)"
)
ALERT_AFTER = (
    "(kind='network' AND network_id=alert_id AND network_id IS NOT NULL AND "
    "sensor_id IS NULL AND signal_id IS NULL) OR (kind='sensor' AND "
    "sensor_id=alert_id AND sensor_id IS NOT NULL AND network_id IS NULL AND "
    "signal_id IS NULL) OR (kind='signal' AND signal_id=alert_id AND "
    "signal_id IS NOT NULL AND network_id IS NULL AND sensor_id IS NULL)"
)


def known_rules(*, dns: bool) -> None:
    constraint = op.f("ck_rule_definitions_known_version")
    op.drop_constraint(constraint, "rule_definitions", type_="check")
    rules = KNOWN_RULES + (",'DNS-001'" if dns else "")
    op.create_check_constraint(
        constraint, "rule_definitions", f"rule_id IN ({rules}) AND version = 1"
    )


def workflow_checks(*, signal: bool) -> None:
    for table, name, after, before in (
        ("investigation_handles", HANDLE_CHECK, HANDLE_AFTER, HANDLE_BEFORE),
        ("manual_incident_alerts", ALERT_CHECK, ALERT_AFTER, ALERT_BEFORE),
    ):
        op.drop_constraint(op.f(name), table, type_="check")
        op.create_check_constraint(op.f(name), table, after if signal else before)


def create_signal_tables() -> None:
    op.create_table(
        "signal_alerts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("family", sa.String(length=16), nullable=False),
        sa.Column("rule_id", sa.String(length=16), nullable=False),
        sa.Column("rule_version", sa.Integer(), nullable=False),
        sa.Column("spec_sha256", sa.String(length=64), nullable=False),
        sa.Column("subject_kind", sa.String(length=16), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("capture_segment_id", sa.Uuid(), nullable=True),
        sa.Column("subject_ip", postgresql.INET(), nullable=True),
        sa.Column("bucket_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("severity", sa.String(length=8), nullable=False),
        sa.Column("evidence_confidence", sa.String(length=7), nullable=False),
        sa.Column("identity_confidence", sa.String(length=7), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=600), nullable=False),
        sa.Column("match_count", sa.Integer(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            CLASSIFICATION,
            name=op.f("ck_signal_alerts_classification"),
        ),
        sa.CheckConstraint(
            SUBJECT_SHAPE,
            name=op.f("ck_signal_alerts_subject_shape"),
        ),
        sa.CheckConstraint("family IN ('dns')", name=op.f("ck_signal_alerts_family")),
        sa.CheckConstraint(
            SEVERITY_SHAPE,
            name=op.f("ck_signal_alerts_severity_shape"),
        ),
        sa.CheckConstraint(
            "spec_sha256 ~ '^[a-f0-9]{64}$'", name=op.f("ck_signal_alerts_spec_digest")
        ),
        sa.CheckConstraint(
            "last_seen_at >= first_seen_at AND updated_at >= created_at",
            name=op.f("ck_signal_alerts_times"),
        ),
        sa.CheckConstraint("match_count >= 1", name=op.f("ck_signal_alerts_match_count")),
        sa.ForeignKeyConstraint(
            ["rule_id", "rule_version", "spec_sha256"],
            [
                "rule_definitions.rule_id",
                "rule_definitions.version",
                "rule_definitions.spec_sha256",
            ],
            name="fk_signal_alerts_rule",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_signal_alerts_segment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_signal_alerts_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_signal_alerts_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_signal_alerts")),
        sa.UniqueConstraint("tenant_id", "id", "device_id", name="uq_signal_alerts_device_binding"),
        sa.UniqueConstraint("tenant_id", "id", "family", name="uq_signal_alerts_family_binding"),
        sa.UniqueConstraint(
            "tenant_id", "id", "rule_id", "rule_version", name="uq_signal_alerts_rule_binding"
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_signal_alerts_tenant_id"),
    )
    op.create_index(
        "ix_signal_alerts_tenant_time",
        "signal_alerts",
        ["tenant_id", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "uq_signal_alerts_device_group",
        "signal_alerts",
        ["tenant_id", "rule_id", "rule_version", "device_id", "bucket_at"],
        unique=True,
        postgresql_where=sa.text("subject_kind = 'device'"),
    )
    op.create_index(
        "uq_signal_alerts_segment_group",
        "signal_alerts",
        ["tenant_id", "rule_id", "rule_version", "capture_segment_id", "subject_ip", "bucket_at"],
        unique=True,
        postgresql_where=sa.text("subject_kind = 'segment_address'"),
    )
    op.create_table(
        "signal_incidents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("family", sa.String(length=16), nullable=False),
        sa.Column("subject_kind", sa.String(length=16), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("capture_segment_id", sa.Uuid(), nullable=True),
        sa.Column("subject_ip", postgresql.INET(), nullable=True),
        sa.Column("bucket_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("severity_max", sa.String(length=8), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("summary", sa.String(length=600), nullable=False),
        sa.Column("alert_count", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("assigned_user_id", sa.Uuid(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_reason", sa.String(length=500), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            RESOLUTION_SHAPE,
            name=op.f("ck_signal_incidents_resolution_shape"),
        ),
        sa.CheckConstraint(
            SUBJECT_SHAPE,
            name=op.f("ck_signal_incidents_subject_shape"),
        ),
        sa.CheckConstraint("family IN ('dns')", name=op.f("ck_signal_incidents_family")),
        sa.CheckConstraint(
            "severity_max IN ('low','medium') AND last_seen_at >= first_seen_at",
            name=op.f("ck_signal_incidents_severity_interval"),
        ),
        sa.CheckConstraint(
            "status IN ('open','under_review','resolved') AND version >= 1",
            name=op.f("ck_signal_incidents_lifecycle"),
        ),
        sa.CheckConstraint("alert_count >= 1", name=op.f("ck_signal_incidents_alert_count")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assigned_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_signal_incidents_assignee",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_signal_incidents_segment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_signal_incidents_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_signal_incidents_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_signal_incidents")),
        sa.UniqueConstraint(
            "tenant_id", "id", "device_id", name="uq_signal_incidents_device_binding"
        ),
        sa.UniqueConstraint("tenant_id", "id", "family", name="uq_signal_incidents_family_binding"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_signal_incidents_tenant_id"),
    )
    op.create_index(
        "ix_signal_incidents_tenant_time",
        "signal_incidents",
        ["tenant_id", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "uq_signal_incidents_device_group",
        "signal_incidents",
        ["tenant_id", "family", "device_id", "bucket_at"],
        unique=True,
        postgresql_where=sa.text("subject_kind = 'device'"),
    )
    op.create_index(
        "uq_signal_incidents_segment_group",
        "signal_incidents",
        ["tenant_id", "family", "capture_segment_id", "subject_ip", "bucket_at"],
        unique=True,
        postgresql_where=sa.text("subject_kind = 'segment_address'"),
    )
    op.create_table(
        "signal_incident_alerts",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("family", sa.String(length=16), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id", "alert_id", "device_id"],
            ["signal_alerts.tenant_id", "signal_alerts.id", "signal_alerts.device_id"],
            name="fk_signal_incident_alerts_alert_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "alert_id", "family"],
            ["signal_alerts.tenant_id", "signal_alerts.id", "signal_alerts.family"],
            name="fk_signal_incident_alerts_alert",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "incident_id", "device_id"],
            ["signal_incidents.tenant_id", "signal_incidents.id", "signal_incidents.device_id"],
            name="fk_signal_incident_alerts_incident_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "incident_id", "family"],
            ["signal_incidents.tenant_id", "signal_incidents.id", "signal_incidents.family"],
            name="fk_signal_incident_alerts_incident",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id", "incident_id", "alert_id", name=op.f("pk_signal_incident_alerts")
        ),
        sa.UniqueConstraint("tenant_id", "alert_id", name="uq_signal_incident_alerts_alert"),
    )
    op.create_table(
        "signal_alert_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_kind", sa.String(length=24), nullable=False),
        sa.Column("dns_observation_id", sa.Uuid(), nullable=True),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("rule_id", sa.String(length=16), nullable=False),
        sa.Column("rule_version", sa.Integer(), nullable=False),
        sa.Column("evaluation_outcome", sa.String(length=14), nullable=False),
        sa.CheckConstraint(
            "evaluation_outcome = 'matched'", name=op.f("ck_signal_alert_evidence_positive_only")
        ),
        sa.CheckConstraint(
            EVIDENCE_REF,
            name=op.f("ck_signal_alert_evidence_typed_ref"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "alert_id", "device_id"],
            ["signal_alerts.tenant_id", "signal_alerts.id", "signal_alerts.device_id"],
            name="fk_signal_evidence_alert_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "alert_id", "rule_id", "rule_version"],
            [
                "signal_alerts.tenant_id",
                "signal_alerts.id",
                "signal_alerts.rule_id",
                "signal_alerts.rule_version",
            ],
            name="fk_signal_evidence_alert",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            [
                "tenant_id",
                "dns_observation_id",
                "device_id",
                "rule_id",
                "rule_version",
                "evaluation_outcome",
            ],
            [
                "dns_observations.tenant_id",
                "dns_observations.id",
                "dns_observations.device_id",
                "dns_observations.rule_id",
                "dns_observations.rule_version",
                "dns_observations.eval_outcome",
            ],
            name="fk_signal_evidence_dns_observation",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_signal_alert_evidence_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_signal_alert_evidence")),
        sa.UniqueConstraint(
            "tenant_id", "dns_observation_id", "rule_id", name="uq_signal_evidence_dns_observation"
        ),
    )
    op.create_index(
        "ix_signal_evidence_alert", "signal_alert_evidence", ["tenant_id", "alert_id"], unique=False
    )


def create_dns_alert_tables() -> None:
    op.create_table(
        "dns_alerts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("rule_id", sa.String(16), nullable=False),
        sa.Column("rule_version", sa.Integer(), nullable=False),
        sa.Column("spec_sha256", sa.String(64), nullable=False),
        sa.Column("bucket_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("severity", sa.String(8), nullable=False),
        sa.Column("evidence_confidence", sa.String(7), nullable=False),
        sa.Column("identity_confidence", sa.String(7), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.String(600), nullable=False),
        sa.Column("match_count", sa.Integer(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_dns_alerts_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_dns_alerts_device",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dns_alerts")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_dns_alerts_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "device_id", "bucket_at", name="uq_dns_alerts_group"),
        sa.CheckConstraint(
            "rule_id = 'DNS-001' AND rule_version = 1", name=op.f("ck_dns_alerts_rule")
        ),
        sa.CheckConstraint(
            "spec_sha256 ~ '^[a-f0-9]{64}$'", name=op.f("ck_dns_alerts_spec_digest")
        ),
        sa.CheckConstraint(
            "severity = 'low' AND evidence_confidence = 'high' AND identity_confidence = 'high'",
            name=op.f("ck_dns_alerts_v1_classification"),
        ),
        sa.CheckConstraint("match_count >= 1", name=op.f("ck_dns_alerts_match_count")),
        sa.CheckConstraint(
            "last_seen_at >= first_seen_at AND updated_at >= created_at",
            name=op.f("ck_dns_alerts_times"),
        ),
    )
    op.create_index("ix_dns_alerts_tenant_time", "dns_alerts", ["tenant_id", "created_at", "id"])
    op.create_table(
        "dns_alert_matches",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("observation_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "alert_id"],
            ["dns_alerts.tenant_id", "dns_alerts.id"],
            name="fk_dns_alert_matches_alert",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "observation_id"],
            ["dns_observations.tenant_id", "dns_observations.id"],
            name="fk_dns_alert_matches_observation",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id", "alert_id", "observation_id", name=op.f("pk_dns_alert_matches")
        ),
        sa.UniqueConstraint("tenant_id", "observation_id", name="uq_dns_alert_matches_observation"),
    )


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    for table in (
        "dns_alerts",
        "dns_alert_matches",
        "dns_observations",
        "rule_definitions",
        "investigation_handles",
        "manual_incident_alerts",
    ):
        connection.exec_driver_sql(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
    known_rules(dns=True)
    encoded = json.dumps(DNS_SPEC, sort_keys=True, separators=(",", ":"))
    op.bulk_insert(
        sa.table(
            "rule_definitions",
            sa.column("rule_id", sa.String),
            sa.column("version", sa.Integer),
            sa.column("spec_json", sa.String),
            sa.column("spec_sha256", sa.String),
        ),
        [
            {
                "rule_id": "DNS-001",
                "version": 1,
                "spec_json": encoded,
                "spec_sha256": hashlib.sha256(encoded.encode()).hexdigest(),
            }
        ],
    )
    op.create_unique_constraint(
        "uq_dns_observations_evidence_binding",
        "dns_observations",
        ["tenant_id", "id", "device_id", "rule_id", "rule_version", "eval_outcome"],
    )
    create_signal_tables()
    op.add_column("investigation_handles", sa.Column("signal_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_handle_signal",
        "investigation_handles",
        "signal_incidents",
        ["tenant_id", "signal_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.add_column("manual_incident_alerts", sa.Column("signal_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_manual_alert_signal",
        "manual_incident_alerts",
        "signal_alerts",
        ["tenant_id", "signal_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    workflow_checks(signal=True)
    backfill(connection)
    op.drop_table("dns_alert_matches")
    op.drop_index("ix_dns_alerts_tenant_time", table_name="dns_alerts")
    op.drop_table("dns_alerts")


def backfill(connection: sa.Connection) -> None:
    """Move DNS-001 alerts with their UUIDs. The audit chain is not rewritten.

    Each alert gets one automatic incident group and a registration snapshot with its current
    (open, version 1) disposition and the migration time, like the earlier network and sensor
    backfills. No creation history, note or actor is invented.
    """
    connection.exec_driver_sql(
        "INSERT INTO signal_alerts (id, tenant_id, family, rule_id, rule_version, spec_sha256, "
        "subject_kind, device_id, bucket_at, severity, evidence_confidence, identity_confidence, "
        "title, description, match_count, first_seen_at, last_seen_at, created_at, updated_at) "
        "SELECT id, tenant_id, 'dns', rule_id, rule_version, spec_sha256, 'device', device_id, "
        "bucket_at, severity, evidence_confidence, identity_confidence, title, description, "
        "match_count, first_seen_at, last_seen_at, created_at, updated_at FROM dns_alerts"
    )
    connection.exec_driver_sql(
        "INSERT INTO signal_alert_evidence (id, tenant_id, alert_id, evidence_kind, "
        "dns_observation_id, device_id, rule_id, rule_version, evaluation_outcome) "
        "SELECT gen_random_uuid(), m.tenant_id, m.alert_id, 'dns_observation', m.observation_id, "
        "a.device_id, a.rule_id, a.rule_version, 'matched' FROM dns_alert_matches m "
        "JOIN dns_alerts a ON a.tenant_id = m.tenant_id AND a.id = m.alert_id"
    )
    connection.exec_driver_sql(
        "CREATE TEMPORARY TABLE _signal_backfill ON COMMIT DROP AS "
        "SELECT tenant_id, id AS alert_id, gen_random_uuid() AS incident_id FROM dns_alerts"
    )
    connection.exec_driver_sql(
        "INSERT INTO signal_incidents (id, tenant_id, family, subject_kind, device_id, bucket_at, "
        "status, severity_max, title, summary, alert_count, version, first_seen_at, last_seen_at, "
        "created_at, updated_at) "
        "SELECT b.incident_id, a.tenant_id, 'dns', 'device', a.device_id, a.bucket_at, 'open', "
        "a.severity, 'Query names outside approved domains', a.description, 1, 1, "
        "a.first_seen_at, a.last_seen_at, a.created_at, a.updated_at "
        "FROM dns_alerts a JOIN _signal_backfill b "
        "ON b.tenant_id = a.tenant_id AND b.alert_id = a.id"
    )
    connection.exec_driver_sql(
        "INSERT INTO signal_incident_alerts (tenant_id, incident_id, alert_id, family, device_id) "
        "SELECT b.tenant_id, b.incident_id, b.alert_id, 'dns', a.device_id FROM _signal_backfill b "
        "JOIN dns_alerts a ON a.tenant_id = b.tenant_id AND a.id = b.alert_id"
    )
    connection.exec_driver_sql(
        "INSERT INTO investigation_handles (tenant_id, kind, id, signal_id, initial_state, "
        "registered_at) SELECT tenant_id, 'signal', incident_id, incident_id, "
        "jsonb_build_object('status', 'open', 'version', 1, 'assigned_user_id', NULL, "
        "'resolved_at', NULL, 'resolution_reason', NULL), clock_timestamp() "
        "FROM _signal_backfill"
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    for table in (
        "signal_alerts",
        "signal_alert_evidence",
        "signal_incidents",
        "signal_incident_alerts",
        "investigation_handles",
        "investigation_receipts",
        "investigation_history",
        "investigation_notes",
        "investigation_hold_revisions",
        "investigation_retirements",
        "manual_incident_alerts",
        "rule_definitions",
    ):
        connection.exec_driver_sql(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
    activity = (
        "SELECT 1 FROM signal_alerts WHERE rule_id <> 'DNS-001' OR family <> 'dns'",
        "SELECT 1 FROM signal_incidents WHERE status <> 'open' OR version <> 1 "
        "OR assigned_user_id IS NOT NULL OR alert_count <> 1",
        "SELECT 1 FROM investigation_receipts WHERE kind = 'signal'",
        "SELECT 1 FROM investigation_history WHERE kind = 'signal'",
        "SELECT 1 FROM investigation_notes WHERE kind = 'signal'",
        "SELECT 1 FROM investigation_hold_revisions WHERE kind = 'signal'",
        "SELECT 1 FROM investigation_retirements WHERE kind = 'signal'",
        "SELECT 1 FROM manual_incident_alerts WHERE signal_id IS NOT NULL",
    )
    if any(connection.scalar(sa.text(f"SELECT EXISTS ({query})")) for query in activity):
        raise RuntimeError("Signal alert activity requires an explicit recovery decision")
    create_dns_alert_tables()
    connection.exec_driver_sql(
        "INSERT INTO dns_alerts (id, tenant_id, device_id, rule_id, rule_version, spec_sha256, "
        "bucket_at, severity, evidence_confidence, identity_confidence, title, description, "
        "match_count, first_seen_at, last_seen_at, created_at, updated_at) "
        "SELECT id, tenant_id, device_id, rule_id, rule_version, spec_sha256, bucket_at, severity, "
        "evidence_confidence, identity_confidence, title, description, match_count, "
        "first_seen_at, last_seen_at, created_at, updated_at FROM signal_alerts"
    )
    connection.exec_driver_sql(
        "INSERT INTO dns_alert_matches (tenant_id, alert_id, observation_id) "
        "SELECT tenant_id, alert_id, dns_observation_id FROM signal_alert_evidence"
    )
    connection.exec_driver_sql("DELETE FROM investigation_handles WHERE kind = 'signal'")
    workflow_checks(signal=False)
    op.drop_constraint("fk_manual_alert_signal", "manual_incident_alerts", type_="foreignkey")
    op.drop_column("manual_incident_alerts", "signal_id")
    op.drop_constraint("fk_handle_signal", "investigation_handles", type_="foreignkey")
    op.drop_column("investigation_handles", "signal_id")
    op.drop_table("signal_incident_alerts")
    op.drop_table("signal_incidents")
    op.drop_table("signal_alert_evidence")
    op.drop_table("signal_alerts")
    op.drop_constraint("uq_dns_observations_evidence_binding", "dns_observations", type_="unique")
    connection.exec_driver_sql("DELETE FROM rule_definitions WHERE rule_id = 'DNS-001'")
    known_rules(dns=False)
