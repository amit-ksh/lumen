"""Add a default-disabled baseline and mapping revision retention period."""

import sqlalchemy as sa
from alembic import op

revision = "0038_configuration_retention"
down_revision = "0037_positive_erasure_chunks"
branch_labels = None
depends_on = None

POLICY = "retention_policy_revisions"
PERIOD = "configuration_revision_days"
CHECK = "ck_retention_policy_revisions_configuration_revision_duration"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.add_column(POLICY, sa.Column(PERIOD, sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f(CHECK),
        POLICY,
        "configuration_revision_days IS NULL OR configuration_revision_days BETWEEN 1 AND 3650",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE retention_policy_revisions IN ACCESS EXCLUSIVE MODE")
    connection.exec_driver_sql("LOCK TABLE audit_events IN SHARE MODE")
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM retention_policy_revisions "
            "WHERE configuration_revision_days IS NOT NULL) OR EXISTS ("
            "SELECT 1 FROM audit_events WHERE action = 'retention.policy_updated' "
            "AND resource_type = 'retention_policy' "
            "AND metadata -> 'fields_changed' ? 'configuration_revision_days')"
        )
    ):
        raise RuntimeError("Configuration retention history requires a recovery decision")
    op.drop_constraint(op.f(CHECK), POLICY, type_="check")
    op.drop_column(POLICY, PERIOD)
