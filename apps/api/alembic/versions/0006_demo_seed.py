"""bind explicit demo provisioning to private delivery bundle"""

import sqlalchemy as sa
from alembic import op

revision = "0006_demo_seed"
down_revision = "0005_sensors"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "demo_seed_runs",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("seed_version", sa.String(length=16), nullable=False),
        sa.Column("bundle_id", sa.Uuid(), nullable=False),
        sa.Column("bundle_digest", sa.String(length=64), nullable=False),
        sa.Column("synthetic_epoch", sa.DateTime(timezone=True), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "bundle_digest ~ '^[a-f0-9]{64}$'", name=op.f("ck_demo_seed_runs_digest_format")
        ),
        sa.CheckConstraint(
            "seed_version ~ '^[a-z][a-z0-9-]{1,15}$'", name=op.f("ck_demo_seed_runs_phase_format")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_demo_seed_runs_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "seed_version", name=op.f("pk_demo_seed_runs")),
    )


def downgrade() -> None:
    raise RuntimeError("Destructive downgrade is disabled; use reviewed recovery")
