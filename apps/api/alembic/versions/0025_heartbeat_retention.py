"""Minimize old heartbeat diagnostics while retaining receipt identity and clocks."""

import sqlalchemy as sa
from alembic import op

revision = "0025_heartbeat_retention"
down_revision = "0024_credential_retention"
branch_labels = None
depends_on = None

HEARTBEAT = "sensor_heartbeats"
POLICY = "retention_policy_revisions"
RECEIPT = "heartbeat_retention_runs"
MARKER_CHECK = "ck_sensor_heartbeats_diagnostic_erasure"
PERIOD_CHECK = "ck_retention_policy_revisions_heartbeat_duration"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.add_column(POLICY, sa.Column("heartbeat_diagnostics_days", sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f(PERIOD_CHECK),
        POLICY,
        "heartbeat_diagnostics_days IS NULL OR heartbeat_diagnostics_days BETWEEN 1 AND 3650",
    )
    op.create_unique_constraint(
        "uq_retention_policy_heartbeat_days",
        POLICY,
        ["tenant_id", "version", "heartbeat_diagnostics_days"],
    )
    op.create_table(
        RECEIPT,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cutoff_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("diagnostics_erased", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id", name=op.f("pk_heartbeat_retention_runs")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.heartbeat_diagnostics_days",
            ],
            name="fk_heartbeat_retention_policy",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_heartbeat_retention_actor",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "diagnostics_erased BETWEEN 0 AND 100",
            name=op.f("ck_heartbeat_retention_runs_batch_size"),
        ),
        sa.CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name=op.f("ck_heartbeat_retention_runs_cutoff_clock"),
        ),
    )
    op.add_column(HEARTBEAT, sa.Column("diagnostic_erasure_run_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_sensor_heartbeats_diagnostic_erasure",
        HEARTBEAT,
        RECEIPT,
        ["tenant_id", "diagnostic_erasure_run_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f(MARKER_CHECK),
        HEARTBEAT,
        "(diagnostic_erasure_run_id IS NULL AND reported_capture_state IS NOT NULL) OR "
        "(diagnostic_erasure_run_id IS NOT NULL AND reported_capture_state IS NULL "
        "AND forwarder_version IS NULL AND zeek_version IS NULL "
        "AND capture_drops IS NULL AND pending_records IS NULL)",
    )
    op.alter_column(HEARTBEAT, "reported_capture_state", nullable=True)
    op.create_index(
        "ix_sensor_heartbeats_erasable",
        HEARTBEAT,
        ["tenant_id", "received_at", "id"],
        postgresql_where=sa.text("diagnostic_erasure_run_id IS NULL"),
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(
        "LOCK TABLE heartbeat_retention_runs, retention_policy_revisions, sensor_heartbeats "
        "IN ACCESS EXCLUSIVE MODE"
    )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM heartbeat_retention_runs) OR EXISTS "
            "(SELECT 1 FROM retention_policy_revisions "
            "WHERE heartbeat_diagnostics_days IS NOT NULL)"
        )
    ):
        raise RuntimeError(
            "Heartbeat diagnostic retention history requires an explicit recovery decision"
        )
    op.drop_index("ix_sensor_heartbeats_erasable", table_name=HEARTBEAT)
    op.alter_column(HEARTBEAT, "reported_capture_state", nullable=False)
    op.drop_constraint(op.f(MARKER_CHECK), HEARTBEAT, type_="check")
    op.drop_constraint("fk_sensor_heartbeats_diagnostic_erasure", HEARTBEAT, type_="foreignkey")
    op.drop_column(HEARTBEAT, "diagnostic_erasure_run_id")
    op.drop_table(RECEIPT)
    op.drop_constraint("uq_retention_policy_heartbeat_days", POLICY, type_="unique")
    op.drop_constraint(op.f(PERIOD_CHECK), POLICY, type_="check")
    op.drop_column(POLICY, "heartbeat_diagnostics_days")
