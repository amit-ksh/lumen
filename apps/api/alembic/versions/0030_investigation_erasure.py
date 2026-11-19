"""Index the typed erasure and receipt paths and protect recorded approvals."""

import sqlalchemy as sa
from alembic import op

revision = "0030_investigation_erasure"
down_revision = "0029_investigation_retirement"
branch_labels = None
depends_on = None

RECEIPTS = "investigation_receipts"
AUDIT = "audit_events"
RECEIPT_INDEX = "ix_investigation_receipts_case"
AUDIT_INDEX = "ix_audit_events_owned_resource"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.create_index(RECEIPT_INDEX, RECEIPTS, ["tenant_id", "kind", "incident_id"])
    op.create_index(AUDIT_INDEX, AUDIT, ["tenant_id", "resource_id"])


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE investigation_retirements IN ACCESS EXCLUSIVE MODE")
    connection.exec_driver_sql("LOCK TABLE audit_events IN SHARE MODE")
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM investigation_retirements) OR EXISTS ("
            "SELECT 1 FROM audit_events WHERE action = 'retention.investigation_content_erased' "
            "OR resource_type = 'investigation_retirement')"
        )
    ):
        raise RuntimeError(
            "Investigation retirement history requires an explicit recovery decision"
        )
    op.drop_index(AUDIT_INDEX, table_name=AUDIT)
    op.drop_index(RECEIPT_INDEX, table_name=RECEIPTS)
