"""Add retained device headers bound to exact tenant approval and audit."""

import sqlalchemy as sa
from alembic import op

revision = "0043_device_erasure"
down_revision = "0042_identity_retention_approval"
branch_labels = None
depends_on = None

TABLE = "retention_device_erasures"
APPROVAL = "retention_identity_approvals"
ACTION = "retention.device_content_erased"
RESOURCE = "device_identity_erasure"
FIELDS = ("asset_tag", "name", "profile", "description")
SHAPE = (
    "(erasure_id IS NULL AND asset_tag IS NOT NULL AND name IS NOT NULL "
    "AND profile IS NOT NULL AND description IS NOT NULL AND "
    "((archived_at IS NULL AND archive_reason IS NULL) OR "
    "(archived_at IS NOT NULL AND archive_reason IS NOT NULL "
    "AND length(trim(archive_reason)) BETWEEN 10 AND 500))) OR "
    "(erasure_id IS NOT NULL AND archived_at IS NOT NULL AND asset_tag IS NULL "
    "AND name IS NULL AND profile IS NULL AND description IS NULL AND archive_reason IS NULL)"
)
ARCHIVE = (
    "(archived_at IS NULL AND archive_reason IS NULL) OR "
    "(archived_at IS NOT NULL AND archive_reason IS NOT NULL "
    "AND length(trim(archive_reason)) BETWEEN 10 AND 500)"
)
DIGESTS = "plan_sha256 ~ '^[0-9a-f]{64}$' AND device_sha256 ~ '^[0-9a-f]{64}$'"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.add_column("devices", sa.Column("erasure_id", sa.Uuid(), nullable=True))
    for name in FIELDS:
        op.alter_column("devices", name, nullable=True)
    op.drop_constraint(op.f("ck_devices_archive_reason_required"), "devices", type_="check")
    op.create_check_constraint(op.f("ck_devices_erasure_shape"), "devices", SHAPE)
    op.create_unique_constraint(
        "uq_device_erasure_marker", "devices", ["tenant_id", "id", "erasure_id"]
    )
    op.create_unique_constraint(
        "uq_identity_approval_device_target", APPROVAL, ["tenant_id", "id", "device_id"]
    )
    op.create_table(
        TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("approval_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("audit_id", sa.Uuid(), nullable=False),
        sa.Column("audit_action", sa.String(64), nullable=False, server_default=ACTION),
        sa.Column("audit_resource_type", sa.String(48), nullable=False, server_default=RESOURCE),
        sa.Column("erased_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("plan_sha256", sa.String(64), nullable=False),
        sa.Column("device_sha256", sa.String(64), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id", name=op.f(f"pk_{TABLE}")),
        sa.UniqueConstraint("tenant_id", "device_id", name="uq_device_erasure_once"),
        sa.UniqueConstraint("tenant_id", "id", "device_id", name="uq_device_erasure_target"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approval_id", "device_id"],
            [f"{APPROVAL}.tenant_id", f"{APPROVAL}.id", f"{APPROVAL}.device_id"],
            name="fk_device_erasure_approval",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "device_id", "id"],
            ["devices.tenant_id", "devices.id", "devices.erasure_id"],
            name="fk_device_erasure_header",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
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
            name="fk_device_erasure_audit",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(DIGESTS, name=op.f(f"ck_{TABLE}_digests")),
        sa.CheckConstraint("isfinite(erased_at)", name=op.f(f"ck_{TABLE}_clock")),
        sa.CheckConstraint(
            f"audit_action = '{ACTION}' AND audit_resource_type = '{RESOURCE}'",
            name=op.f(f"ck_{TABLE}_audit_binding"),
        ),
    )
    op.create_foreign_key(
        "fk_devices_erasure_receipt",
        "devices",
        TABLE,
        ["tenant_id", "erasure_id", "id"],
        ["tenant_id", "id", "device_id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE audit_events IN SHARE MODE")
    connection.exec_driver_sql(
        "LOCK TABLE retention_device_erasures, devices IN ACCESS EXCLUSIVE MODE"
    )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM retention_device_erasures) OR "
            "EXISTS (SELECT 1 FROM devices WHERE erasure_id IS NOT NULL) OR "
            "EXISTS (SELECT 1 FROM audit_events WHERE action = :action OR "
            "resource_type = :resource)"
        ),
        {"action": ACTION, "resource": RESOURCE},
    ):
        raise RuntimeError("Erased device history requires a recovery decision")
    op.drop_constraint("fk_devices_erasure_receipt", "devices", type_="foreignkey")
    op.drop_table(TABLE)
    op.drop_constraint("uq_identity_approval_device_target", APPROVAL, type_="unique")
    op.drop_constraint("uq_device_erasure_marker", "devices", type_="unique")
    op.drop_constraint(op.f("ck_devices_erasure_shape"), "devices", type_="check")
    op.create_check_constraint(op.f("ck_devices_archive_reason_required"), "devices", ARCHIVE)
    for name in FIELDS:
        op.alter_column("devices", name, nullable=False)
    op.drop_column("devices", "erasure_id")
