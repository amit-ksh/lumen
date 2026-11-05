"""Index bounded tenant event-time browsing without changing stored facts."""

from alembic import op

revision = "0014_event_browse"
down_revision = "0013_sensor_gaps"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_events_tenant_observed", "network_events", ["tenant_id", "observed_at", "id"]
    )


def downgrade() -> None:
    op.drop_index("ix_events_tenant_observed", table_name="network_events")
