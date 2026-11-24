"""Synthetic DNS observations, approved-domain baselines and DNS-001 alerts (ADR-0047)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0043_dns_observations"
down_revision = "0042_pcap_sources"
branch_labels = None
depends_on = None

POLICY = "retention_policy_revisions"
RESERVED_QUERY = (
    "length(query) BETWEEN 1 AND 253 AND query = lower(query) "
    "AND query ~ '^[a-z0-9_.-]+$' AND query !~ '[.][.]' "
    "AND (query ~ '(^|[.])(test|example|invalid)$' "
    "OR (qtype = 'PTR' AND query ~ '(^|[.])(in-addr|ip6)[.]arpa$'))"
)
RESERVED_SUFFIX = (
    "length(suffix) BETWEEN 1 AND 253 AND suffix = lower(suffix) "
    "AND suffix ~ '^[a-z0-9_.-]+$' AND suffix !~ '[.][.]' "
    "AND (suffix ~ '(^|[.])(test|example|invalid)$' "
    "OR suffix ~ '(^|[.])(in-addr|ip6)[.]arpa$')"
)


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.add_column(
        "workspace_settings",
        sa.Column("dns_enrichment_enabled", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "sensors",
        sa.Column("dns_enrichment_opt_in", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(POLICY, sa.Column("dns_observation_days", sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f(f"ck_{POLICY}_dns_observation_days_duration"),
        POLICY,
        "dns_observation_days IS NULL OR dns_observation_days BETWEEN 1 AND 3650",
    )
    op.add_column(
        "baseline_revisions",
        sa.Column("domain_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        op.f("ck_baseline_revisions_domain_count_bound"),
        "baseline_revisions",
        "domain_count BETWEEN 0 AND 100",
    )
    op.create_check_constraint(
        op.f("ck_baseline_revisions_domain_retired_empty"),
        "baseline_revisions",
        "state <> 'retired' OR domain_count = 0",
    )
    op.create_check_constraint(
        op.f("ck_baseline_revisions_domain_erasure_shape"),
        "baseline_revisions",
        "erasure_id IS NULL OR domain_count = 0",
    )
    op.create_table(
        "baseline_domains",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("suffix", sa.String(253), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_baseline_domains_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "revision_id"],
            ["baseline_revisions.tenant_id", "baseline_revisions.id"],
            name="fk_baseline_domains_tenant_revision",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_baseline_domains")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_baseline_domains_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "revision_id", "suffix", name="uq_baseline_domains_suffix"
        ),
        sa.CheckConstraint(RESERVED_SUFFIX, name=op.f("ck_baseline_domains_reserved_suffix")),
    )
    op.create_table(
        "dns_observations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("sensor_id", sa.Uuid(), nullable=False),
        sa.Column("capture_segment_id", sa.Uuid(), nullable=False),
        sa.Column("accepted_credential_id", sa.Uuid(), nullable=False),
        sa.Column("dns_fingerprint_version", sa.Integer(), nullable=False),
        sa.Column("source_event_id", sa.String(128), nullable=False),
        sa.Column("stable_record_key", sa.String(128), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("record_hash", sa.String(64), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("time_quality", sa.String(16), nullable=False),
        sa.Column("origin_ip", postgresql.INET(), nullable=False),
        sa.Column("responder_ip", postgresql.INET(), nullable=False),
        sa.Column("responder_port", sa.Integer(), nullable=False),
        sa.Column("transport", sa.String(3), nullable=False),
        sa.Column("query", sa.String(253), nullable=False),
        sa.Column("qtype", sa.String(5), nullable=False),
        sa.Column("rcode", sa.String(8), nullable=True),
        sa.Column("answers", postgresql.ARRAY(postgresql.INET()), nullable=False),
        sa.Column("identity_status", sa.String(9), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("mapping_id", sa.Uuid(), nullable=True),
        sa.Column("mapping_revision_id", sa.Uuid(), nullable=True),
        sa.Column("identity_method", sa.String(12), nullable=False),
        sa.Column("identity_confidence", sa.String(7), nullable=False),
        sa.Column("baseline_revision_id", sa.Uuid(), nullable=True),
        sa.Column("baseline_reason", sa.String(20), nullable=False),
        sa.Column("rule_id", sa.String(16), nullable=False),
        sa.Column("rule_version", sa.Integer(), nullable=False),
        sa.Column("rule_spec_sha256", sa.String(64), nullable=False),
        sa.Column("eval_outcome", sa.String(14), nullable=False),
        sa.Column("eval_reason", sa.String(32), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_dns_observations_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "capture_segment_id"],
            ["sensors.tenant_id", "sensors.id", "sensors.capture_segment_id"],
            name="fk_dns_observations_sensor_segment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "accepted_credential_id"],
            [
                "sensor_credentials.tenant_id",
                "sensor_credentials.sensor_id",
                "sensor_credentials.id",
            ],
            name="fk_dns_observations_credential",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_dns_observations_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "mapping_revision_id", "mapping_id"],
            ["mapping_revisions.tenant_id", "mapping_revisions.id", "mapping_revisions.mapping_id"],
            name="fk_dns_observations_mapping_revision",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "baseline_revision_id"],
            ["baseline_revisions.tenant_id", "baseline_revisions.id"],
            name="fk_dns_observations_baseline_revision",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dns_observations")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_dns_observations_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "sensor_id", "fingerprint", name="uq_dns_observations_fingerprint"
        ),
        sa.UniqueConstraint(
            "tenant_id", "sensor_id", "stable_record_key", name="uq_dns_observations_stable_key"
        ),
        sa.CheckConstraint(
            "dns_fingerprint_version = 1", name=op.f("ck_dns_observations_versions")
        ),
        sa.CheckConstraint(
            "fingerprint ~ '^[a-f0-9]{64}$' AND record_hash ~ '^[a-f0-9]{64}$' "
            "AND rule_spec_sha256 ~ '^[a-f0-9]{64}$'",
            name=op.f("ck_dns_observations_digests"),
        ),
        sa.CheckConstraint(
            "stable_record_key ~ '^[A-Za-z0-9_.:-]{1,128}$'",
            name=op.f("ck_dns_observations_stable_key"),
        ),
        sa.CheckConstraint(
            "source_event_id ~ '^[A-Za-z0-9]{1,128}$'", name=op.f("ck_dns_observations_source_key")
        ),
        sa.CheckConstraint(
            "responder_port BETWEEN 0 AND 65535", name=op.f("ck_dns_observations_ports")
        ),
        sa.CheckConstraint(
            "transport IN ('tcp','udp')", name=op.f("ck_dns_observations_transport")
        ),
        sa.CheckConstraint(
            "qtype IN ('A','AAAA','CNAME','PTR','SRV')", name=op.f("ck_dns_observations_qtype")
        ),
        sa.CheckConstraint(
            "rcode IS NULL OR rcode IN "
            "('NOERROR','FORMERR','SERVFAIL','NXDOMAIN','NOTIMP','REFUSED')",
            name=op.f("ck_dns_observations_rcode"),
        ),
        sa.CheckConstraint(RESERVED_QUERY, name=op.f("ck_dns_observations_reserved_query")),
        sa.CheckConstraint(
            "cardinality(answers) <= 8", name=op.f("ck_dns_observations_answers_bound")
        ),
        sa.CheckConstraint(
            "time_quality IN ('normal','skew_suspected')",
            name=op.f("ck_dns_observations_time_quality"),
        ),
        sa.CheckConstraint(
            "masklen(origin_ip) = CASE family(origin_ip) WHEN 4 THEN 32 ELSE 128 END "
            "AND masklen(responder_ip) = CASE family(responder_ip) WHEN 4 THEN 32 ELSE 128 END",
            name=op.f("ck_dns_observations_host_addresses"),
        ),
        sa.CheckConstraint(
            "identity_status IN ('resolved','unknown','ambiguous')",
            name=op.f("ck_dns_observations_identity_status"),
        ),
        sa.CheckConstraint(
            "(identity_status = 'resolved' AND device_id IS NOT NULL AND mapping_id IS NOT NULL "
            "AND mapping_revision_id IS NOT NULL AND identity_method = 'static_ip' "
            "AND identity_confidence IN ('high','medium','low')) OR "
            "(identity_status <> 'resolved' AND device_id IS NULL AND mapping_id IS NULL "
            "AND mapping_revision_id IS NULL AND identity_method = 'unresolved' "
            "AND identity_confidence = 'unknown' AND baseline_revision_id IS NULL)",
            name=op.f("ck_dns_observations_identity_binding"),
        ),
        sa.CheckConstraint(
            "baseline_reason IN ('active','missing','not_yet_effective','retired','expired',"
            "'inventory_archived','identity_unresolved')",
            name=op.f("ck_dns_observations_baseline_reason"),
        ),
        sa.CheckConstraint(
            "baseline_reason <> 'active' OR baseline_revision_id IS NOT NULL",
            name=op.f("ck_dns_observations_active_baseline"),
        ),
        sa.CheckConstraint(
            "rule_id = 'DNS-001' AND rule_version = 1", name=op.f("ck_dns_observations_rule")
        ),
        sa.CheckConstraint(
            "eval_outcome IN ('matched','not_matched','not_applicable') AND eval_reason IN "
            "('identity_unresolved','identity_not_high','baseline_not_active',"
            "'domain_baseline_not_configured','within_approved_domains','domain_not_approved')",
            name=op.f("ck_dns_observations_evaluation"),
        ),
        sa.CheckConstraint(
            "(eval_outcome = 'matched' AND eval_reason = 'domain_not_approved' "
            "AND device_id IS NOT NULL) OR "
            "(eval_outcome = 'not_matched' AND eval_reason = 'within_approved_domains') OR "
            "(eval_outcome = 'not_applicable' AND eval_reason IN ('identity_unresolved',"
            "'identity_not_high','baseline_not_active','domain_baseline_not_configured'))",
            name=op.f("ck_dns_observations_decision_shape"),
        ),
    )
    op.create_index(
        "ix_dns_observations_tenant_observed",
        "dns_observations",
        ["tenant_id", "observed_at", "id"],
    )
    op.create_index(
        "ix_dns_observations_tenant_received",
        "dns_observations",
        ["tenant_id", "received_at", "id"],
    )
    op.create_index(
        "ix_dns_observations_tenant_origin",
        "dns_observations",
        ["tenant_id", "origin_ip", "observed_at"],
    )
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


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    for table in (
        "dns_observations",
        "dns_alerts",
        "baseline_domains",
        "workspace_settings",
        "sensors",
        POLICY,
        "baseline_revisions",
    ):
        connection.exec_driver_sql(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM dns_observations) "
            "OR EXISTS (SELECT 1 FROM dns_alerts) "
            "OR EXISTS (SELECT 1 FROM baseline_domains) "
            "OR EXISTS (SELECT 1 FROM workspace_settings WHERE dns_enrichment_enabled) "
            "OR EXISTS (SELECT 1 FROM sensors WHERE dns_enrichment_opt_in) "
            "OR EXISTS (SELECT 1 FROM retention_policy_revisions "
            "WHERE dns_observation_days IS NOT NULL) "
            "OR EXISTS (SELECT 1 FROM baseline_revisions WHERE domain_count <> 0)"
        )
    ):
        raise RuntimeError("DNS enrichment data requires a recovery decision before downgrade")
    op.drop_table("dns_alert_matches")
    op.drop_index("ix_dns_alerts_tenant_time", table_name="dns_alerts")
    op.drop_table("dns_alerts")
    for index in ("origin", "received", "observed"):
        op.drop_index(f"ix_dns_observations_tenant_{index}", table_name="dns_observations")
    op.drop_table("dns_observations")
    op.drop_table("baseline_domains")
    for name in ("domain_erasure_shape", "domain_retired_empty", "domain_count_bound"):
        op.drop_constraint(
            op.f(f"ck_baseline_revisions_{name}"), "baseline_revisions", type_="check"
        )
    op.drop_column("baseline_revisions", "domain_count")
    op.drop_constraint(op.f(f"ck_{POLICY}_dns_observation_days_duration"), POLICY, type_="check")
    op.drop_column(POLICY, "dns_observation_days")
    op.drop_column("sensors", "dns_enrichment_opt_in")
    op.drop_column("workspace_settings", "dns_enrichment_enabled")
