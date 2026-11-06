"""Add an actual manual-alert reverse membership lookup index."""

from alembic import op

revision = "0017_monitoring_reads"
down_revision = "0016_investigation_workflow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_manual_alert_reverse",
        "manual_incident_alerts",
        ["tenant_id", "kind", "alert_id", "case_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_manual_alert_reverse", table_name="manual_incident_alerts")
