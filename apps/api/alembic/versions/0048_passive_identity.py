"""Passive DHCP/ARP identity, hardware bindings and ID-001/ID-002 signal rules (ADR-0048)."""
# ruff: noqa: E501

import hashlib
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0048_passive_identity"
down_revision = "0047_signal_alerts"
branch_labels = None
depends_on = None

POLICY = "retention_policy_revisions"
# Frozen copies of the ID-001/ID-002 v1 specifications. Migrations never import application code.
ID_001_SPEC = {
    "rule_id": "ID-001",
    "version": 1,
    "predicate": "bound_mac_observed_at_new_address",
    "identity": "approved_hardware_binding_effective_at_observation",
    "prior": "latest_earlier_observation_same_segment_and_mac",
    "static_mapping": "overrides",
    "severity": "low",
    "evidence_confidence": "high",
    "grouping_seconds": 300,
    "grouping_key": "device_bucket",
    "input": "synthetic_passive_identity_only",
}
ID_002_SPEC = {
    "rule_id": "ID-002",
    "version": 1,
    "predicate": "address_claimed_by_multiple_macs",
    "window_seconds": 60,
    "window": "inclusive_either_direction",
    "scope": "same_segment_same_address",
    "witness": "snapshot_of_claiming_observations",
    "severity": "medium",
    "evidence_confidence": "medium",
    "grouping_seconds": 300,
    "grouping_key": "segment_address_bucket",
    "input": "synthetic_passive_identity_only",
}
KNOWN_BEFORE = "'NET-001','NET-002','NET-003','NET-004','SYS-001','DNS-001'"
KNOWN_AFTER = KNOWN_BEFORE + ",'ID-001','ID-002'"
DNS_CLASSIFICATION = (
    "(rule_id = 'DNS-001' AND rule_version = 1 AND family = 'dns' AND subject_kind = 'device' "
    "AND severity = 'low' AND evidence_confidence = 'high' AND identity_confidence = 'high')"
)
CLASSIFICATION_AFTER = (
    DNS_CLASSIFICATION + " OR (rule_id = 'ID-001' AND rule_version = 1 AND family = 'identity' "
    "AND subject_kind = 'device' AND severity = 'low' AND evidence_confidence = 'high' "
    "AND identity_confidence IN ('medium','low')) OR "
    "(rule_id = 'ID-002' AND rule_version = 1 AND family = 'identity' "
    "AND subject_kind = 'segment_address' AND severity = 'medium' "
    "AND evidence_confidence = 'medium' AND identity_confidence = 'unknown')"
)
REF_BEFORE = (
    "evidence_kind = 'dns_observation' AND dns_observation_id IS NOT NULL AND device_id IS NOT NULL"
)
REF_AFTER = (
    "(evidence_kind = 'dns_observation' AND dns_observation_id IS NOT NULL "
    "AND identity_evaluation_id IS NULL AND device_id IS NOT NULL "
    "AND capture_segment_id IS NULL AND subject_ip IS NULL) OR "
    "(evidence_kind = 'identity_evaluation' AND identity_evaluation_id IS NOT NULL "
    "AND dns_observation_id IS NULL AND ("
    "(rule_id = 'ID-001' AND device_id IS NOT NULL AND capture_segment_id IS NULL "
    "AND subject_ip IS NULL) OR "
    "(rule_id = 'ID-002' AND device_id IS NULL AND capture_segment_id IS NOT NULL "
    "AND subject_ip IS NOT NULL)))"
)
FAMILY_TABLES = (
    ("signal_alerts", "ck_signal_alerts_family"),
    ("signal_incidents", "ck_signal_incidents_family"),
)
IDENTITY_TABLES = (
    "identity_rule_evaluations",
    "passive_identity_observations",
    "device_hardware_binding_revisions",
    "device_hardware_bindings",
)

TABLES = (
    (
        "device_hardware_bindings",
        "CREATE TABLE device_hardware_bindings (\n\tid UUID NOT NULL, \n\ttenant_id UUID NOT NULL, \n\tdevice_id UUID NOT NULL, \n\tcapture_segment_id UUID NOT NULL, \n\tmac VARCHAR(17) NOT NULL, \n\tversion INTEGER NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tCONSTRAINT pk_device_hardware_bindings PRIMARY KEY (id), \n\tCONSTRAINT uq_device_hardware_bindings_tenant_id_id UNIQUE (tenant_id, id), \n\tCONSTRAINT uq_device_hardware_bindings_segment_mac UNIQUE (tenant_id, capture_segment_id, mac), \n\tCONSTRAINT fk_device_hardware_bindings_device FOREIGN KEY(tenant_id, device_id) REFERENCES devices (tenant_id, id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_device_hardware_bindings_segment FOREIGN KEY(tenant_id, capture_segment_id) REFERENCES capture_segments (tenant_id, id) ON DELETE RESTRICT, \n\tCONSTRAINT ck_device_hardware_bindings_synthetic_mac CHECK (mac ~ '^02(:[0-9a-f]{2}){5}$'), \n\tCONSTRAINT ck_device_hardware_bindings_version_positive CHECK (version >= 1), \n\tCONSTRAINT fk_device_hardware_bindings_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT\n)",
    ),
    (
        "device_hardware_binding_revisions",
        "CREATE TABLE device_hardware_binding_revisions (\n\tid UUID NOT NULL, \n\ttenant_id UUID NOT NULL, \n\tbinding_id UUID NOT NULL, \n\tversion INTEGER NOT NULL, \n\tstate VARCHAR(7) NOT NULL, \n\teffective_from TIMESTAMP WITH TIME ZONE NOT NULL, \n\teffective_until TIMESTAMP WITH TIME ZONE, \n\trationale VARCHAR(500) NOT NULL, \n\tactor_user_id UUID NOT NULL, \n\trecorded_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tCONSTRAINT pk_device_hardware_binding_revisions PRIMARY KEY (id), \n\tCONSTRAINT uq_device_binding_revisions_tenant_id_id UNIQUE (tenant_id, id), \n\tCONSTRAINT uq_device_binding_revisions_parent_binding UNIQUE (tenant_id, id, binding_id), \n\tCONSTRAINT uq_device_binding_revisions_version UNIQUE (tenant_id, binding_id, version), \n\tCONSTRAINT fk_device_binding_revisions_binding FOREIGN KEY(tenant_id, binding_id) REFERENCES device_hardware_bindings (tenant_id, id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_device_binding_revisions_actor FOREIGN KEY(tenant_id, actor_user_id) REFERENCES users (tenant_id, id) ON DELETE RESTRICT, \n\tCONSTRAINT ck_device_hardware_binding_revisions_version_positive CHECK (version >= 1), \n\tCONSTRAINT ck_device_hardware_binding_revisions_state CHECK (state IN ('active','retired')), \n\tCONSTRAINT ck_device_hardware_binding_revisions_interval_order CHECK (effective_until IS NULL OR effective_until > effective_from), \n\tCONSTRAINT ck_device_hardware_binding_revisions_not_backdated CHECK (effective_from >= recorded_at), \n\tCONSTRAINT ck_device_hardware_binding_revisions_rationale_length CHECK (length(trim(rationale)) BETWEEN 10 AND 500), \n\tCONSTRAINT fk_device_hardware_binding_revisions_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT\n)",
    ),
    (
        "passive_identity_observations",
        "CREATE TABLE passive_identity_observations (\n\tid UUID NOT NULL, \n\ttenant_id UUID NOT NULL, \n\tsensor_id UUID NOT NULL, \n\tcapture_segment_id UUID NOT NULL, \n\taccepted_credential_id UUID NOT NULL, \n\tidentity_fingerprint_version INTEGER NOT NULL, \n\tsource_event_id VARCHAR(128) NOT NULL, \n\tstable_record_key VARCHAR(128) NOT NULL, \n\tfingerprint VARCHAR(64) NOT NULL, \n\trecord_hash VARCHAR(64) NOT NULL, \n\tobserved_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\treceived_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\ttime_quality VARCHAR(16) NOT NULL, \n\tobservation_kind VARCHAR(16) NOT NULL, \n\tmac VARCHAR(17) NOT NULL, \n\tip INET NOT NULL, \n\tlease_seconds INTEGER, \n\tdevice_id UUID, \n\tbinding_id UUID, \n\tbinding_revision_id UUID, \n\tidentity_method VARCHAR(16) NOT NULL, \n\tidentity_confidence VARCHAR(7) NOT NULL, \n\tCONSTRAINT pk_passive_identity_observations PRIMARY KEY (id), \n\tCONSTRAINT uq_passive_identity_tenant_id_id UNIQUE (tenant_id, id), \n\tCONSTRAINT uq_passive_identity_segment_binding UNIQUE (tenant_id, id, capture_segment_id), \n\tCONSTRAINT uq_passive_identity_fingerprint UNIQUE (tenant_id, sensor_id, fingerprint), \n\tCONSTRAINT uq_passive_identity_stable_key UNIQUE (tenant_id, sensor_id, stable_record_key), \n\tCONSTRAINT fk_passive_identity_sensor_segment FOREIGN KEY(tenant_id, sensor_id, capture_segment_id) REFERENCES sensors (tenant_id, id, capture_segment_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_passive_identity_credential FOREIGN KEY(tenant_id, sensor_id, accepted_credential_id) REFERENCES sensor_credentials (tenant_id, sensor_id, id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_passive_identity_device FOREIGN KEY(tenant_id, device_id) REFERENCES devices (tenant_id, id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_passive_identity_binding_revision FOREIGN KEY(tenant_id, binding_revision_id, binding_id) REFERENCES device_hardware_binding_revisions (tenant_id, id, binding_id) ON DELETE RESTRICT, \n\tCONSTRAINT ck_passive_identity_observations_versions CHECK (identity_fingerprint_version = 1), \n\tCONSTRAINT ck_passive_identity_observations_digests CHECK (fingerprint ~ '^[a-f0-9]{64}$' AND record_hash ~ '^[a-f0-9]{64}$'), \n\tCONSTRAINT ck_passive_identity_observations_stable_key CHECK (stable_record_key ~ '^[A-Za-z0-9_.:-]{1,128}$'), \n\tCONSTRAINT ck_passive_identity_observations_source_key CHECK (source_event_id ~ '^[A-Za-z0-9]{1,128}$'), \n\tCONSTRAINT ck_passive_identity_observations_synthetic_mac CHECK (mac ~ '^02(:[0-9a-f]{2}){5}$'), \n\tCONSTRAINT ck_passive_identity_observations_kind CHECK (observation_kind IN ('dhcp_lease','arp_observation')), \n\tCONSTRAINT ck_passive_identity_observations_lease_shape CHECK ((observation_kind = 'dhcp_lease' AND lease_seconds BETWEEN 60 AND 604800) OR (observation_kind = 'arp_observation' AND lease_seconds IS NULL)), \n\tCONSTRAINT ck_passive_identity_observations_host_address CHECK (masklen(ip) = CASE family(ip) WHEN 4 THEN 32 ELSE 128 END), \n\tCONSTRAINT ck_passive_identity_observations_time_quality CHECK (time_quality IN ('normal','skew_suspected')), \n\tCONSTRAINT ck_passive_identity_observations_identity_binding CHECK ((device_id IS NOT NULL AND binding_id IS NOT NULL AND binding_revision_id IS NOT NULL AND identity_method = observation_kind AND identity_confidence = CASE observation_kind WHEN 'dhcp_lease' THEN 'medium' ELSE 'low' END) OR (device_id IS NULL AND binding_id IS NULL AND binding_revision_id IS NULL AND identity_method = 'unresolved' AND identity_confidence = 'unknown')), \n\tCONSTRAINT fk_passive_identity_observations_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT\n)",
    ),
    (
        "identity_rule_evaluations",
        "CREATE TABLE identity_rule_evaluations (\n\tid UUID NOT NULL, \n\ttenant_id UUID NOT NULL, \n\tobservation_id UUID NOT NULL, \n\tcapture_segment_id UUID NOT NULL, \n\trule_id VARCHAR(16) NOT NULL, \n\trule_version INTEGER NOT NULL, \n\trule_spec_sha256 VARCHAR(64) NOT NULL, \n\tsubject_kind VARCHAR(16) NOT NULL, \n\tdevice_id UUID, \n\tsubject_ip INET NOT NULL, \n\tbinding_revision_id UUID, \n\teval_outcome VARCHAR(14) NOT NULL, \n\teval_reason VARCHAR(32) NOT NULL, \n\twitness JSONB, \n\tevaluated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tCONSTRAINT pk_identity_rule_evaluations PRIMARY KEY (id), \n\tCONSTRAINT uq_identity_evaluations_observation_rule UNIQUE (tenant_id, observation_id, rule_id, rule_version), \n\tCONSTRAINT uq_identity_evaluations_device_binding UNIQUE (tenant_id, id, device_id, rule_id, rule_version, eval_outcome), \n\tCONSTRAINT uq_identity_evaluations_segment_binding UNIQUE (tenant_id, id, capture_segment_id, subject_ip, rule_id, rule_version, eval_outcome), \n\tCONSTRAINT fk_identity_evaluations_observation FOREIGN KEY(tenant_id, observation_id, capture_segment_id) REFERENCES passive_identity_observations (tenant_id, id, capture_segment_id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_identity_evaluations_device FOREIGN KEY(tenant_id, device_id) REFERENCES devices (tenant_id, id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_identity_evaluations_binding_revision FOREIGN KEY(tenant_id, binding_revision_id) REFERENCES device_hardware_binding_revisions (tenant_id, id) ON DELETE RESTRICT, \n\tCONSTRAINT fk_identity_evaluations_rule FOREIGN KEY(rule_id, rule_version, rule_spec_sha256) REFERENCES rule_definitions (rule_id, version, spec_sha256) ON DELETE RESTRICT, \n\tCONSTRAINT ck_identity_rule_evaluations_rule CHECK (rule_id IN ('ID-001','ID-002') AND rule_version = 1), \n\tCONSTRAINT ck_identity_rule_evaluations_outcome CHECK (eval_outcome IN ('matched','not_matched','not_applicable')), \n\tCONSTRAINT ck_identity_rule_evaluations_decision_shape CHECK ((rule_id = 'ID-001' AND subject_kind = 'device' AND ((eval_outcome = 'matched' AND eval_reason = 'bound_mac_new_address' AND device_id IS NOT NULL AND witness IS NOT NULL) OR (eval_outcome = 'not_matched' AND eval_reason = 'same_address_as_prior' AND device_id IS NOT NULL AND witness IS NULL) OR (eval_outcome = 'not_applicable' AND eval_reason IN ('mac_not_bound','static_mapping_overrides','no_prior_observation') AND witness IS NULL))) OR (rule_id = 'ID-002' AND subject_kind = 'segment_address' AND device_id IS NULL AND ((eval_outcome = 'matched' AND eval_reason = 'address_claimed_by_multiple_macs' AND witness IS NOT NULL) OR (eval_outcome = 'not_matched' AND eval_reason = 'single_mac_claim' AND witness IS NULL)))), \n\tCONSTRAINT ck_identity_rule_evaluations_witness_bound CHECK (witness IS NULL OR (jsonb_typeof(witness) = 'object' AND pg_column_size(witness) <= 4096)), \n\tCONSTRAINT fk_identity_rule_evaluations_tenant_id_tenants FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT\n)",
    ),
)
INDEXES = (
    "CREATE INDEX ix_device_hardware_bindings_device ON device_hardware_bindings (tenant_id, device_id, id)",
    "CREATE INDEX ix_device_binding_revisions_time ON device_hardware_binding_revisions (tenant_id, binding_id, effective_from)",
    "CREATE INDEX ix_passive_identity_segment_ip ON passive_identity_observations (tenant_id, capture_segment_id, ip, observed_at)",
    "CREATE INDEX ix_passive_identity_segment_mac ON passive_identity_observations (tenant_id, capture_segment_id, mac, observed_at)",
    "CREATE INDEX ix_passive_identity_tenant_observed ON passive_identity_observations (tenant_id, observed_at, id)",
    "CREATE INDEX ix_identity_evaluations_tenant_time ON identity_rule_evaluations (tenant_id, evaluated_at, id)",
)


def digest(spec: dict[str, object]) -> str:
    encoded = json.dumps(spec, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def replace_check(table: str, name: str, expression: str) -> None:
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, expression)


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    for table in ("rule_definitions", "signal_alerts", "signal_alert_evidence", "signal_incidents"):
        connection.exec_driver_sql(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
    op.add_column(
        "workspace_settings",
        sa.Column("passive_identity_enabled", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "sensors",
        sa.Column("passive_identity_opt_in", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(POLICY, sa.Column("passive_identity_days", sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f(f"ck_{POLICY}_passive_identity_days_duration"),
        POLICY,
        "passive_identity_days IS NULL OR passive_identity_days BETWEEN 1 AND 3650",
    )
    replace_check(
        "rule_definitions",
        "ck_rule_definitions_known_version",
        f"rule_id IN ({KNOWN_AFTER}) AND version = 1",
    )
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
                "rule_id": spec["rule_id"],
                "version": 1,
                "spec_json": json.dumps(spec, sort_keys=True, separators=(",", ":")),
                "spec_sha256": digest(spec),
            }
            for spec in (ID_001_SPEC, ID_002_SPEC)
        ],
    )
    for _, statement in TABLES:
        connection.exec_driver_sql(statement)
    for statement in INDEXES:
        connection.exec_driver_sql(statement)
    for table, name in FAMILY_TABLES:
        replace_check(table, name, "family IN ('dns','identity')")
    replace_check("signal_alerts", "ck_signal_alerts_classification", CLASSIFICATION_AFTER)
    op.create_unique_constraint(
        "uq_signal_alerts_segment_binding",
        "signal_alerts",
        ["tenant_id", "id", "capture_segment_id", "subject_ip"],
    )
    evidence = "signal_alert_evidence"
    op.add_column(evidence, sa.Column("identity_evaluation_id", sa.Uuid(), nullable=True))
    op.add_column(evidence, sa.Column("capture_segment_id", sa.Uuid(), nullable=True))
    op.add_column(evidence, sa.Column("subject_ip", postgresql.INET(), nullable=True))
    replace_check(evidence, "ck_signal_alert_evidence_typed_ref", REF_AFTER)
    op.create_unique_constraint(
        "uq_signal_evidence_identity_evaluation",
        evidence,
        ["tenant_id", "identity_evaluation_id", "rule_id"],
    )
    op.create_foreign_key(
        "fk_signal_evidence_identity_device",
        evidence,
        "identity_rule_evaluations",
        [
            "tenant_id",
            "identity_evaluation_id",
            "device_id",
            "rule_id",
            "rule_version",
            "evaluation_outcome",
        ],
        ["tenant_id", "id", "device_id", "rule_id", "rule_version", "eval_outcome"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_signal_evidence_identity_segment",
        evidence,
        "identity_rule_evaluations",
        [
            "tenant_id",
            "identity_evaluation_id",
            "capture_segment_id",
            "subject_ip",
            "rule_id",
            "rule_version",
            "evaluation_outcome",
        ],
        [
            "tenant_id",
            "id",
            "capture_segment_id",
            "subject_ip",
            "rule_id",
            "rule_version",
            "eval_outcome",
        ],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_signal_evidence_alert_segment",
        evidence,
        "signal_alerts",
        ["tenant_id", "alert_id", "capture_segment_id", "subject_ip"],
        ["tenant_id", "id", "capture_segment_id", "subject_ip"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    for table in (
        *IDENTITY_TABLES,
        "signal_alerts",
        "signal_alert_evidence",
        "signal_incidents",
        "rule_definitions",
        "workspace_settings",
        "sensors",
        POLICY,
    ):
        connection.exec_driver_sql(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
    blockers = (
        "SELECT 1 FROM passive_identity_observations",
        "SELECT 1 FROM device_hardware_bindings",
        "SELECT 1 FROM identity_rule_evaluations",
        "SELECT 1 FROM signal_alerts WHERE family = 'identity'",
        "SELECT 1 FROM signal_incidents WHERE family = 'identity'",
        "SELECT 1 FROM workspace_settings WHERE passive_identity_enabled",
        "SELECT 1 FROM sensors WHERE passive_identity_opt_in",
        f"SELECT 1 FROM {POLICY} WHERE passive_identity_days IS NOT NULL",
    )
    if any(connection.scalar(sa.text(f"SELECT EXISTS ({query})")) for query in blockers):
        raise RuntimeError(
            "Passive identity data or settings require an explicit recovery decision"
        )
    evidence = "signal_alert_evidence"
    for name in (
        "fk_signal_evidence_alert_segment",
        "fk_signal_evidence_identity_segment",
        "fk_signal_evidence_identity_device",
    ):
        op.drop_constraint(name, evidence, type_="foreignkey")
    op.drop_constraint("uq_signal_evidence_identity_evaluation", evidence, type_="unique")
    replace_check(evidence, "ck_signal_alert_evidence_typed_ref", REF_BEFORE)
    for column in ("subject_ip", "capture_segment_id", "identity_evaluation_id"):
        op.drop_column(evidence, column)
    op.drop_constraint("uq_signal_alerts_segment_binding", "signal_alerts", type_="unique")
    replace_check("signal_alerts", "ck_signal_alerts_classification", DNS_CLASSIFICATION)
    for table, name in FAMILY_TABLES:
        replace_check(table, name, "family IN ('dns')")
    for table in IDENTITY_TABLES:
        op.drop_table(table)
    connection.exec_driver_sql("DELETE FROM rule_definitions WHERE rule_id IN ('ID-001','ID-002')")
    replace_check(
        "rule_definitions",
        "ck_rule_definitions_known_version",
        f"rule_id IN ({KNOWN_BEFORE}) AND version = 1",
    )
    op.drop_constraint(op.f(f"ck_{POLICY}_passive_identity_days_duration"), POLICY, type_="check")
    op.drop_column(POLICY, "passive_identity_days")
    op.drop_column("sensors", "passive_identity_opt_in")
    op.drop_column("workspace_settings", "passive_identity_enabled")
