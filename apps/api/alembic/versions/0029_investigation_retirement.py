"""Store typed retirement separately from detector-facing case identities."""

import sqlalchemy as sa
from alembic import op

revision = "0029_investigation_retirement"
down_revision = "0028_investigation_expiry_policy"
branch_labels = None
depends_on = None

TABLE = "investigation_retirements"
POLICY = "retention_policy_revisions"
DURATION = "uq_retention_policy_investigation_days"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.create_unique_constraint(
        DURATION, POLICY, ["tenant_id", "version", "closed_investigation_days"]
    )
    op.create_table(
        TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("investigation_version", sa.Integer(), nullable=False),
        sa.Column("hold_version", sa.Integer(), nullable=False),
        sa.Column("age_basis_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "kind", "incident_id", name=op.f("pk_" + TABLE)),
        sa.UniqueConstraint(
            "tenant_id", "operation_id", name="uq_investigation_retirement_operation"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "kind", "incident_id"],
            [
                "investigation_handles.tenant_id",
                "investigation_handles.kind",
                "investigation_handles.id",
            ],
            name="fk_investigation_retirement_case",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_investigation_retirement_actor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [POLICY + ".tenant_id", POLICY + ".version", POLICY + ".closed_investigation_days"],
            name="fk_investigation_retirement_policy",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "investigation_version > 0 AND hold_version >= 0",
            name=op.f("ck_" + TABLE + "_review_versions"),
        ),
        sa.CheckConstraint(
            "retention_days BETWEEN 1 AND 3650 "
            "AND age_basis_at <= retired_at - retention_days * INTERVAL '24 hours'",
            name=op.f("ck_" + TABLE + "_age"),
        ),
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE investigation_retirements IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM investigation_retirements)")):
        raise RuntimeError(
            "Investigation retirement history requires an explicit recovery decision"
        )
    op.drop_table(TABLE)
    op.drop_constraint(DURATION, POLICY, type_="unique")
