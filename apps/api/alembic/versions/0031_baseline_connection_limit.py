"""Store an explicitly approved connection-volume limit on immutable baselines."""

import sqlalchemy as sa
from alembic import op

revision = "0031_baseline_connection_limit"
down_revision = "0030_investigation_erasure"
branch_labels = None
depends_on = None

TABLE = "baseline_revisions"
COLUMN = "connection_byte_limit"
CHECK = "ck_baseline_revisions_connection_byte_limit"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.add_column(TABLE, sa.Column(COLUMN, sa.BigInteger(), nullable=True))
    op.create_check_constraint(
        op.f(CHECK),
        TABLE,
        "connection_byte_limit IS NULL OR "
        "(state = 'active' AND connection_byte_limit BETWEEN 1 AND 9223372036854775807)",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE baseline_revisions IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM baseline_revisions "
            "WHERE connection_byte_limit IS NOT NULL)"
        )
    ):
        raise RuntimeError("Approved volume limits require an explicit recovery decision")
    op.drop_constraint(op.f(CHECK), TABLE, type_="check")
    op.drop_column(TABLE, COLUMN)
