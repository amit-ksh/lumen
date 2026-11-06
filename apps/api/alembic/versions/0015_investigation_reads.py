"""Add bounded sensor investigation and positive snapshot browsing indexes."""

from alembic import op

revision = "0015_investigation_reads"
down_revision = "0014_event_browse"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_gap_alerts_tenant_time", "sensor_gap_alerts", ["tenant_id", "created_at", "id"]
    )
    op.create_index(
        "ix_gap_incidents_tenant_time", "sensor_gap_incidents", ["tenant_id", "created_at", "id"]
    )
    op.create_index(
        "ix_failure_snapshots_evaluation",
        "failure_window_snapshots",
        ["tenant_id", "evaluation_id", "recorded_at", "id"],
    )


def downgrade() -> None:
    op.drop_index("ix_failure_snapshots_evaluation", table_name="failure_window_snapshots")
    op.drop_index("ix_gap_incidents_tenant_time", table_name="sensor_gap_incidents")
    op.drop_index("ix_gap_alerts_tenant_time", table_name="sensor_gap_alerts")
