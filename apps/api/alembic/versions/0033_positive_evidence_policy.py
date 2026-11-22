"""Add a default-disabled positive-evidence retention period."""

import sqlalchemy as sa
from alembic import op

revision = "0033_positive_evidence_policy"
down_revision = "0032_connection_volume_rule"
branch_labels = None
depends_on = None

POLICY = "retention_policy_revisions"
PERIOD = "positive_evidence_days"
CHECK = "ck_retention_policy_revisions_positive_evidence_duration"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.add_column(POLICY, sa.Column(PERIOD, sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f(CHECK),
        POLICY,
        "positive_evidence_days IS NULL OR positive_evidence_days BETWEEN 1 AND 3650",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE retention_policy_revisions IN ACCESS EXCLUSIVE MODE")
    connection.exec_driver_sql("LOCK TABLE audit_events IN SHARE MODE")
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM retention_policy_revisions "
            "WHERE positive_evidence_days IS NOT NULL) OR EXISTS ("
            "SELECT 1 FROM audit_events WHERE action = 'retention.policy_updated' "
            "AND resource_type = 'retention_policy' "
            "AND metadata -> 'fields_changed' ? 'positive_evidence_days')"
        )
    ):
        raise RuntimeError("Positive evidence retention history requires a recovery decision")
    op.drop_constraint(op.f(CHECK), POLICY, type_="check")
    op.drop_column(POLICY, PERIOD)
