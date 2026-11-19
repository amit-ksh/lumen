"""Owner-approved removal of expired private saved predicates."""

import sqlalchemy as sa
from alembic import op

revision = "0026_saved_filter_retention"
down_revision = "0025_heartbeat_retention"
branch_labels = None
depends_on = None

POLICY = "saved_filter_retention_policies"
RUN = "saved_filter_retention_runs"
MARKER = "saved_filter_expiries"
FILTER_INDEX = "ix_saved_filters_owner_last_saved"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.create_index(FILTER_INDEX, "saved_filters", ["tenant_id", "owner_id", "updated_at", "id"])
    op.create_table(
        POLICY,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "owner_id", "version", name=op.f("pk_" + POLICY)),
        sa.ForeignKeyConstraint(
            ["tenant_id", "owner_id"],
            ["users.tenant_id", "users.id"],
            name="fk_filter_retention_policy_owner",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "owner_id",
            "version",
            "retention_days",
            name="uq_filter_retention_policy_days",
        ),
        sa.CheckConstraint(
            "version BETWEEN 1 AND 2147483647", name=op.f("ck_" + POLICY + "_version_range")
        ),
        sa.CheckConstraint(
            "retention_days IS NULL OR retention_days BETWEEN 1 AND 3650",
            name=op.f("ck_" + POLICY + "_days"),
        ),
    )
    op.create_table(
        RUN,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cutoff_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("includes_events", sa.Boolean(), nullable=False),
        sa.Column("filters_removed", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "owner_id", "id", name=op.f("pk_" + RUN)),
        sa.ForeignKeyConstraint(
            ["tenant_id", "owner_id", "policy_version", "retention_days"],
            [
                POLICY + ".tenant_id",
                POLICY + ".owner_id",
                POLICY + ".version",
                POLICY + ".retention_days",
            ],
            name="fk_filter_retention_run_policy",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "filters_removed BETWEEN 0 AND 100", name=op.f("ck_" + RUN + "_batch_size")
        ),
        sa.CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name=op.f("ck_" + RUN + "_cutoff_clock"),
        ),
    )
    op.create_table(
        MARKER,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("filter_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("resource", sa.String(16), nullable=False),
        sa.Column("deleted_version", sa.Integer(), nullable=False),
        sa.Column("last_saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "owner_id", "filter_id", name=op.f("pk_" + MARKER)),
        sa.ForeignKeyConstraint(
            ["tenant_id", "owner_id", "run_id"],
            [RUN + ".tenant_id", RUN + ".owner_id", RUN + ".id"],
            name="fk_filter_expiry_run",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "resource IN ('events', 'alerts', 'incidents')", name=op.f("ck_" + MARKER + "_resource")
        ),
        sa.CheckConstraint(
            "deleted_version BETWEEN 1 AND 2147483647",
            name=op.f("ck_" + MARKER + "_version_range"),
        ),
    )
    op.create_index("ix_saved_filter_expiries_run", MARKER, ["tenant_id", "owner_id", "run_id"])


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(
        "LOCK TABLE saved_filter_retention_policies, saved_filter_retention_runs, "
        "saved_filter_expiries IN ACCESS EXCLUSIVE MODE"
    )
    if connection.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM saved_filter_retention_policies)")):
        raise RuntimeError("Saved-filter retention history requires an explicit recovery decision")
    op.drop_table(MARKER)
    op.drop_table(RUN)
    op.drop_table(POLICY)
    op.drop_index(FILTER_INDEX, table_name="saved_filters")
