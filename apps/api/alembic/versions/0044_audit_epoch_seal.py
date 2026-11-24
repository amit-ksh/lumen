"""Add the tenant-owned audit epoch seal receipt."""

import sqlalchemy as sa
from alembic import op

revision = "0044_audit_epoch_seal"
down_revision = "0043_device_erasure"
branch_labels = None
depends_on = None

TABLE = "audit_epoch_seals"
ACTION = "retention.audit_epoch_sealed"
RESOURCE = "audit_epoch_seal"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.create_table(
        TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("audit_id", sa.Uuid(), nullable=False),
        sa.Column("audit_action", sa.String(64), nullable=False, server_default=ACTION),
        sa.Column("audit_resource_type", sa.String(48), nullable=False, server_default=RESOURCE),
        sa.Column("format_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("max_entries", sa.Integer(), nullable=False),
        sa.Column("through_sequence", sa.BigInteger(), nullable=False),
        sa.Column("head_sequence", sa.BigInteger(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cutoff", sa.DateTime(timezone=True), nullable=False),
        sa.Column("latest_occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("through_hash", sa.String(64), nullable=False),
        sa.Column("head_hash", sa.String(64), nullable=False),
        sa.Column("dependency_sha256", sa.String(64), nullable=False),
        sa.Column("plan_sha256", sa.String(64), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id", name=op.f(f"pk_{TABLE}")),
        sa.UniqueConstraint("tenant_id", name="uq_audit_epoch_seal_tenant"),
        sa.UniqueConstraint("tenant_id", "audit_id", name="uq_audit_epoch_seal_audit"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "audit_id", "actor_id", "audit_resource_type", "id", "audit_action"],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_audit_epoch_seal_audit",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("format_version = 1", name=op.f(f"ck_{TABLE}_version")),
        sa.CheckConstraint(
            "retention_days BETWEEN 1 AND 3650 AND max_entries BETWEEN 1 AND 10000 AND "
            "through_sequence > 0 AND through_sequence <= head_sequence AND "
            "head_sequence <= max_entries AND head_sequence < 10000",
            name=op.f(f"ck_{TABLE}_bounds"),
        ),
        sa.CheckConstraint(
            "isfinite(checked_at) AND isfinite(cutoff) AND isfinite(latest_occurred_at) AND "
            "latest_occurred_at <= cutoff AND cutoff < checked_at",
            name=op.f(f"ck_{TABLE}_clocks"),
        ),
        sa.CheckConstraint(
            "through_hash ~ '^[0-9a-f]{64}$' AND head_hash ~ '^[0-9a-f]{64}$' AND "
            "dependency_sha256 ~ '^[0-9a-f]{64}$' AND plan_sha256 ~ '^[0-9a-f]{64}$'",
            name=op.f(f"ck_{TABLE}_digests"),
        ),
        sa.CheckConstraint(
            f"audit_action = '{ACTION}' AND audit_resource_type = '{RESOURCE}'",
            name=op.f(f"ck_{TABLE}_vocabulary"),
        ),
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE audit_events IN SHARE MODE")
    connection.exec_driver_sql("LOCK TABLE audit_epoch_seals IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM audit_epoch_seals) OR "
            "EXISTS (SELECT 1 FROM audit_events WHERE action = :action OR "
            "resource_type = :resource)"
        ),
        {"action": ACTION, "resource": RESOURCE},
    ):
        raise RuntimeError("Audit epoch seal history requires a recovery decision")
    op.drop_table(TABLE)
