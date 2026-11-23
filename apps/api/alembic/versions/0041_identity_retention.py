"""Add separate default-disabled inventory and source identity periods."""

import sqlalchemy as sa
from alembic import op

revision = "0041_identity_retention"
down_revision = "0040_configuration_erasure"
branch_labels = None
depends_on = None

POLICY = "retention_policy_revisions"
PERIODS = ("archived_device_days", "completed_source_identity_days")


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    for column in PERIODS:
        op.add_column(POLICY, sa.Column(column, sa.Integer(), nullable=True))
        op.create_check_constraint(
            op.f(f"ck_{POLICY}_{column}_duration"),
            POLICY,
            f"{column} IS NULL OR {column} BETWEEN 1 AND 3650",
        )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE retention_policy_revisions IN ACCESS EXCLUSIVE MODE")
    connection.exec_driver_sql("LOCK TABLE audit_events IN SHARE MODE")
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM retention_policy_revisions "
            "WHERE archived_device_days IS NOT NULL OR completed_source_identity_days IS NOT NULL) "
            "OR EXISTS (SELECT 1 FROM audit_events WHERE action = 'retention.policy_updated' "
            "AND resource_type = 'retention_policy' AND "
            "metadata -> 'fields_changed' ?| "
            "ARRAY['archived_device_days','completed_source_identity_days'])"
        )
    ):
        raise RuntimeError("Identity retention history requires a recovery decision")
    for column in reversed(PERIODS):
        op.drop_constraint(op.f(f"ck_{POLICY}_{column}_duration"), POLICY, type_="check")
        op.drop_column(POLICY, column)
