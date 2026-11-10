"""Add explicit tenant-owned presentation overrides without backfilled approvals."""

import sqlalchemy as sa
from alembic import op

revision = "0018_workspace_settings"
down_revision = "0017_monitoring_reads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspace_settings",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("display_label", sa.String(length=100), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "version BETWEEN 1 AND 2147483647", name=op.f("ck_workspace_settings_version_range")
        ),
        sa.CheckConstraint(
            "length(display_label) BETWEEN 1 AND 100 AND display_label = btrim(display_label) "
            "AND display_label !~ '[[:cntrl:]]'",
            name=op.f("ck_workspace_settings_label_format"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_workspace_settings_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "updated_by"],
            ["users.tenant_id", "users.id"],
            name="fk_workspace_settings_tenant_updater",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("tenant_id", name=op.f("pk_workspace_settings")),
    )


def downgrade() -> None:
    op.drop_table("workspace_settings")
