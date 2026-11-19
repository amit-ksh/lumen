"""Add an unset-by-default period for closed investigation expiry review."""

import sqlalchemy as sa
from alembic import op

revision = "0028_investigation_expiry_policy"
down_revision = "0027_investigation_holds"
branch_labels = None
depends_on = None

POLICY = "retention_policy_revisions"
PERIOD = "closed_investigation_days"
CHECK = "ck_retention_policy_revisions_investigation_duration"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.add_column(POLICY, sa.Column(PERIOD, sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f(CHECK),
        POLICY,
        "closed_investigation_days IS NULL OR closed_investigation_days BETWEEN 1 AND 3650",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE retention_policy_revisions IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM retention_policy_revisions "
            "WHERE closed_investigation_days IS NOT NULL) OR EXISTS ("
            "SELECT 1 FROM audit_events WHERE action = 'retention.policy_updated' "
            "AND resource_type = 'retention_policy' "
            "AND metadata -> 'fields_changed' ? 'closed_investigation_days')"
        )
    ):
        raise RuntimeError("Closed investigation retention history requires a recovery decision")
    op.drop_constraint(op.f(CHECK), POLICY, type_="check")
    op.drop_column(POLICY, PERIOD)
