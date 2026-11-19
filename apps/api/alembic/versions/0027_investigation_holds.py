"""Preserve explicit investigation hold decisions independently of case status."""

import sqlalchemy as sa
from alembic import op

revision = "0027_investigation_holds"
down_revision = "0026_saved_filter_retention"
branch_labels = None
depends_on = None

TABLE = "investigation_hold_revisions"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.create_table(
        TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("investigation_version", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("held", sa.Boolean(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint(
            "tenant_id", "kind", "incident_id", "version", name=op.f("pk_" + TABLE)
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "kind", "incident_id"],
            [
                "investigation_handles.tenant_id",
                "investigation_handles.kind",
                "investigation_handles.id",
            ],
            name="fk_investigation_hold_parent",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_id"],
            ["users.tenant_id", "users.id"],
            name="fk_investigation_hold_actor",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "operation_id", name="uq_investigation_hold_operation"),
        sa.CheckConstraint(
            "version BETWEEN 1 AND 2147483647", name=op.f("ck_" + TABLE + "_version_range")
        ),
        sa.CheckConstraint(
            "investigation_version BETWEEN 1 AND 2147483647",
            name=op.f("ck_" + TABLE + "_investigation_version_range"),
        ),
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE investigation_hold_revisions IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM investigation_hold_revisions) OR EXISTS ("
            "SELECT 1 FROM audit_events WHERE action = 'incident.retention_hold_changed' "
            "OR resource_type = 'investigation_retention_hold')"
        )
    ):
        raise RuntimeError("Investigation hold history requires an explicit recovery decision")
    op.drop_table(TABLE)
