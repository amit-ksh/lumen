"""Signal-evidence retention: expiry markers, observation fences and purge receipts (ADR-0061)."""

import sqlalchemy as sa
from alembic import op

revision = "0046_signal_evidence_retention"
down_revision = "0045_passive_identity"
branch_labels = None
depends_on = None

POLICY = "retention_policy_revisions"
EXPIRY = "positive_evidence_expiries"
CASE = "positive_evidence_expiry_cases"
FENCE = "positive_evidence_expiry_observations"
ERASURE = "positive_evidence_erasure_runs"
ALERT = "signal_alerts"
INCIDENT = "signal_incidents"
MARKER = "evidence_expiry_id"
DNS_RUNS = "dns_retention_runs"
IDENTITY_RUNS = "identity_retention_runs"

COUNTS_BEFORE = (
    "source_count BETWEEN 1 AND 10000 AND case_count BETWEEN 1 AND alert_count "
    "AND alert_count BETWEEN 1 AND 10000 "
    "AND source_count + case_count + alert_count <= 10000"
)
COUNTS_AFTER = (
    "(review_kind = 'network' AND source_count BETWEEN 1 AND 10000 "
    "AND case_count BETWEEN 1 AND alert_count AND alert_count BETWEEN 1 AND 10000 "
    "AND source_count + case_count + alert_count <= 10000) OR "
    "(review_kind = 'signal' AND source_count = 0 AND case_count = 1 "
    "AND alert_count BETWEEN 1 AND 10000 "
    "AND case_count + alert_count + observation_count <= 10000)"
)
SHAPE = (
    "(review_kind = 'network' AND review_family IS NULL AND review_source_id IS NOT NULL "
    "AND review_incident_id IS NULL AND observation_count = 0) OR "
    "(review_kind = 'signal' AND review_family IN ('dns','identity') "
    "AND review_source_id IS NULL AND review_incident_id IS NOT NULL "
    "AND observation_count BETWEEN 1 AND 10000)"
)
PHASES = "jsonb_array_length(phase_manifest) = 12"
PHASES_WIDE = "jsonb_array_length(phase_manifest) BETWEEN 1 AND 12"
GENERATED = {
    "positive_days": "CASE WHEN review_kind = 'network' THEN retention_days END",
    "dns_days": "CASE WHEN review_family = 'dns' THEN retention_days END",
    "identity_days": "CASE WHEN review_family = 'identity' THEN retention_days END",
}
GROUPS = (
    (
        ALERT,
        "uq_signal_alerts_device_group",
        ["tenant_id", "rule_id", "rule_version", "device_id", "bucket_at"],
        "subject_kind = 'device'",
    ),
    (
        ALERT,
        "uq_signal_alerts_segment_group",
        ["tenant_id", "rule_id", "rule_version", "capture_segment_id", "subject_ip", "bucket_at"],
        "subject_kind = 'segment_address'",
    ),
    (
        INCIDENT,
        "uq_signal_incidents_device_group",
        ["tenant_id", "family", "device_id", "bucket_at"],
        "subject_kind = 'device'",
    ),
    (
        INCIDENT,
        "uq_signal_incidents_segment_group",
        ["tenant_id", "family", "capture_segment_id", "subject_ip", "bucket_at"],
        "subject_kind = 'segment_address'",
    ),
)


def replace_phase_check(expression: str) -> None:
    name = op.f("ck_" + ERASURE + "_phase_shape")
    op.drop_constraint(name, ERASURE, type_="check")
    op.create_check_constraint(
        name,
        ERASURE,
        "CASE WHEN jsonb_typeof(phase_manifest) = 'array' "
        f"THEN {expression} ELSE false END AND octet_length(phase_manifest::text) <= 4096",
    )


def run_table(name: str, column: str, short: str) -> None:
    op.create_table(
        name,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cutoff_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("observations_erased", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id", name=op.f("pk_" + name)),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                POLICY + ".tenant_id",
                POLICY + ".version",
                POLICY + "." + column,
            ],
            name=f"fk_{short}_retention_policy",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name=f"fk_{short}_retention_actor",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "observations_erased BETWEEN 0 AND 100", name=op.f("ck_" + name + "_batch_size")
        ),
        sa.CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name=op.f("ck_" + name + "_cutoff_clock"),
        ),
    )


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    for table in (POLICY, EXPIRY, CASE, ERASURE, ALERT, INCIDENT):
        connection.exec_driver_sql(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")

    # Policy revisions need unique keys so approvals can bind the exact period they used.
    op.create_unique_constraint(
        "uq_retention_policy_dns_days", POLICY, ["tenant_id", "version", "dns_observation_days"]
    )
    op.create_unique_constraint(
        "uq_retention_policy_identity_days",
        POLICY,
        ["tenant_id", "version", "passive_identity_days"],
    )

    # Approvals: network components keep their exact shape; signal components have no source.
    op.add_column(
        EXPIRY, sa.Column("review_kind", sa.String(8), server_default="network", nullable=False)
    )
    op.add_column(EXPIRY, sa.Column("review_family", sa.String(16), nullable=True))
    op.add_column(EXPIRY, sa.Column("review_incident_id", sa.Uuid(), nullable=True))
    op.add_column(
        EXPIRY, sa.Column("observation_count", sa.Integer(), server_default="0", nullable=False)
    )
    op.alter_column(EXPIRY, "review_source_id", nullable=True)
    for column, expression in GENERATED.items():
        op.add_column(
            EXPIRY, sa.Column(column, sa.Integer(), sa.Computed(expression, persisted=True))
        )
    op.drop_constraint("fk_positive_expiry_policy", EXPIRY, type_="foreignkey")
    for column, policy_column, name in (
        ("positive_days", "positive_evidence_days", "fk_positive_expiry_policy"),
        ("dns_days", "dns_observation_days", "fk_positive_expiry_dns_policy"),
        ("identity_days", "passive_identity_days", "fk_positive_expiry_identity_policy"),
    ):
        op.create_foreign_key(
            name,
            EXPIRY,
            POLICY,
            ["tenant_id", "policy_version", column],
            ["tenant_id", "version", policy_column],
            ondelete="RESTRICT",
        )
    op.drop_constraint(op.f("ck_" + EXPIRY + "_review_counts"), EXPIRY, type_="check")
    op.create_check_constraint(op.f("ck_" + EXPIRY + "_review_counts"), EXPIRY, COUNTS_AFTER)
    op.create_check_constraint(op.f("ck_" + EXPIRY + "_review_shape"), EXPIRY, SHAPE)
    op.create_foreign_key(
        "fk_positive_expiry_review_incident",
        EXPIRY,
        INCIDENT,
        ["tenant_id", "review_incident_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )

    # Closed cases may now be signal incidents (retirement markers already carry kind).
    op.drop_constraint(op.f("ck_" + CASE + "_network_only"), CASE, type_="check")
    op.create_check_constraint(
        op.f("ck_" + CASE + "_known_kind"), CASE, "kind IN ('network','signal')"
    )

    # Typed fences. No FK to the observation tables: erasure must be able to remove them.
    op.create_table(
        FENCE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_kind", sa.String(24), nullable=False),
        sa.Column("evidence_ref_id", sa.Uuid(), nullable=False),
        sa.Column("expiry_id", sa.Uuid(), nullable=False),
        sa.Column("identity_observation_id", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint(
            "tenant_id", "evidence_kind", "evidence_ref_id", name=op.f("pk_" + FENCE)
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "expiry_id"],
            [EXPIRY + ".tenant_id", EXPIRY + ".id"],
            name="fk_positive_expiry_fence_operation",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "(evidence_kind = 'dns_observation' AND identity_observation_id IS NULL) OR "
            "(evidence_kind = 'identity_evaluation' AND identity_observation_id IS NOT NULL)",
            name=op.f("ck_" + FENCE + "_typed_ref"),
        ),
    )
    op.create_index("ix_positive_expiry_fences_operation", FENCE, ["tenant_id", "expiry_id"])

    # Erasure manifests may be shorter than the source-bound twelve phases.
    replace_phase_check(PHASES_WIDE)

    # Markers on the closed group. The marker stays NULL for live groups.
    for table in (ALERT, INCIDENT):
        op.add_column(table, sa.Column(MARKER, sa.Uuid(), nullable=True))
    op.add_column(ALERT, sa.Column("expired_incident_id", sa.Uuid(), nullable=True))
    op.create_unique_constraint(
        "uq_signal_incidents_expiry_group", INCIDENT, ["tenant_id", "id", MARKER]
    )
    op.create_foreign_key(
        "fk_signal_incidents_expiry_case",
        INCIDENT,
        CASE,
        ["tenant_id", "id", MARKER],
        ["tenant_id", "incident_id", "expiry_id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f("ck_" + ALERT + "_expiry_group_shape"),
        ALERT,
        "(evidence_expiry_id IS NULL) = (expired_incident_id IS NULL)",
    )
    op.create_foreign_key(
        "fk_signal_alerts_expired_membership",
        ALERT,
        "signal_incident_alerts",
        ["tenant_id", "expired_incident_id", "id"],
        ["tenant_id", "incident_id", "alert_id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_signal_alerts_expiry_group",
        ALERT,
        INCIDENT,
        ["tenant_id", "expired_incident_id", MARKER],
        ["tenant_id", "id", MARKER],
        ondelete="RESTRICT",
    )
    for table, name, columns, predicate in GROUPS:
        op.drop_index(name, table_name=table)
        op.create_index(
            name,
            table,
            columns,
            unique=True,
            postgresql_where=sa.text(f"{predicate} AND evidence_expiry_id IS NULL"),
        )

    run_table(DNS_RUNS, "dns_observation_days", "dns")
    run_table(IDENTITY_RUNS, "passive_identity_days", "identity")


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    for table in (EXPIRY, FENCE, DNS_RUNS, IDENTITY_RUNS, ALERT, INCIDENT, "audit_events"):
        connection.exec_driver_sql(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
    blockers = (
        f"SELECT 1 FROM {EXPIRY} WHERE review_kind = 'signal'",
        f"SELECT 1 FROM {FENCE}",
        f"SELECT 1 FROM {CASE} WHERE kind = 'signal'",
        f"SELECT 1 FROM {ALERT} WHERE evidence_expiry_id IS NOT NULL",
        f"SELECT 1 FROM {INCIDENT} WHERE evidence_expiry_id IS NOT NULL",
        f"SELECT 1 FROM {DNS_RUNS}",
        f"SELECT 1 FROM {IDENTITY_RUNS}",
        f"SELECT 1 FROM {ERASURE} WHERE jsonb_array_length(phase_manifest) <> 12",
    )
    if any(connection.scalar(sa.text(f"SELECT EXISTS ({query})")) for query in blockers):
        raise RuntimeError(
            "Signal evidence retention history requires an explicit recovery decision"
        )
    op.drop_table(IDENTITY_RUNS)
    op.drop_table(DNS_RUNS)
    for table, name, columns, predicate in GROUPS:
        op.drop_index(name, table_name=table)
        op.create_index(name, table, columns, unique=True, postgresql_where=sa.text(predicate))
    op.drop_constraint("fk_signal_alerts_expiry_group", ALERT, type_="foreignkey")
    op.drop_constraint("fk_signal_alerts_expired_membership", ALERT, type_="foreignkey")
    op.drop_constraint(op.f("ck_" + ALERT + "_expiry_group_shape"), ALERT, type_="check")
    op.drop_constraint("fk_signal_incidents_expiry_case", INCIDENT, type_="foreignkey")
    op.drop_constraint("uq_signal_incidents_expiry_group", INCIDENT, type_="unique")
    op.drop_column(ALERT, "expired_incident_id")
    for table in (ALERT, INCIDENT):
        op.drop_column(table, MARKER)
    replace_phase_check(PHASES)
    op.drop_index("ix_positive_expiry_fences_operation", table_name=FENCE)
    op.drop_table(FENCE)
    op.drop_constraint(op.f("ck_" + CASE + "_known_kind"), CASE, type_="check")
    op.create_check_constraint(op.f("ck_" + CASE + "_network_only"), CASE, "kind = 'network'")
    op.drop_constraint("fk_positive_expiry_review_incident", EXPIRY, type_="foreignkey")
    op.drop_constraint(op.f("ck_" + EXPIRY + "_review_shape"), EXPIRY, type_="check")
    op.drop_constraint(op.f("ck_" + EXPIRY + "_review_counts"), EXPIRY, type_="check")
    op.create_check_constraint(op.f("ck_" + EXPIRY + "_review_counts"), EXPIRY, COUNTS_BEFORE)
    for name in (
        "fk_positive_expiry_identity_policy",
        "fk_positive_expiry_dns_policy",
        "fk_positive_expiry_policy",
    ):
        op.drop_constraint(name, EXPIRY, type_="foreignkey")
    op.create_foreign_key(
        "fk_positive_expiry_policy",
        EXPIRY,
        POLICY,
        ["tenant_id", "policy_version", "retention_days"],
        ["tenant_id", "version", "positive_evidence_days"],
        ondelete="RESTRICT",
    )
    for column in ("identity_days", "dns_days", "positive_days"):
        op.drop_column(EXPIRY, column)
    op.alter_column(EXPIRY, "review_source_id", nullable=False)
    for column in ("observation_count", "review_incident_id", "review_family", "review_kind"):
        op.drop_column(EXPIRY, column)
    op.drop_constraint("uq_retention_policy_identity_days", POLICY, type_="unique")
    op.drop_constraint("uq_retention_policy_dns_days", POLICY, type_="unique")
