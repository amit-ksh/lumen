"""Persist scoped configuration retention approvals and immutable audit links."""

import sqlalchemy as sa
from alembic import op

revision = "0039_config_retention_approval"
down_revision = "0038_configuration_retention"
branch_labels = None
depends_on = None

POLICY = "retention_policy_revisions"
TABLE = "retention_configuration_approvals"
POLICY_KEY = "uq_retention_policy_configuration_days"
ACTION = "retention.configuration_revision_approved"
RESOURCE = "configuration_retention_approval"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.create_unique_constraint(
        POLICY_KEY, POLICY, ["tenant_id", "version", "configuration_revision_days"]
    )
    op.create_table(
        TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=False),
        sa.Column("baseline_revision_id", sa.Uuid(), nullable=True),
        sa.Column("mapping_revision_id", sa.Uuid(), nullable=True),
        sa.Column("published_version", sa.Integer(), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("audit_id", sa.Uuid(), nullable=False),
        sa.Column("audit_action", sa.String(64), server_default=ACTION, nullable=False),
        sa.Column("audit_resource_type", sa.String(48), server_default=RESOURCE, nullable=False),
        sa.Column("review_sha256", sa.String(64), nullable=False),
        sa.Column("age_basis_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("review_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id", name=op.f("pk_" + TABLE)),
        sa.ForeignKeyConstraint(
            ["tenant_id", "baseline_revision_id", "parent_id"],
            [
                "baseline_revisions.tenant_id",
                "baseline_revisions.id",
                "baseline_revisions.baseline_id",
            ],
            name="fk_config_approval_baseline_revision",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "mapping_revision_id", "parent_id"],
            ["mapping_revisions.tenant_id", "mapping_revisions.id", "mapping_revisions.mapping_id"],
            name="fk_config_approval_mapping_revision",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [f"{POLICY}.tenant_id", f"{POLICY}.version", f"{POLICY}.configuration_revision_days"],
            name="fk_config_approval_policy",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_config_approval_actor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "audit_id", "approved_by", "audit_resource_type", "id", "audit_action"],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_config_approval_audit",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "(kind = 'baseline' AND baseline_revision_id IS NOT NULL "
            "AND mapping_revision_id IS NULL) OR "
            "(kind = 'mapping' AND mapping_revision_id IS NOT NULL "
            "AND baseline_revision_id IS NULL)",
            name=op.f("ck_" + TABLE + "_revision_kind"),
        ),
        sa.CheckConstraint(
            f"audit_action = '{ACTION}' AND audit_resource_type = '{RESOURCE}'",
            name=op.f("ck_" + TABLE + "_audit_binding"),
        ),
        sa.CheckConstraint(
            "review_sha256 ~ '^[0-9a-f]{64}$' AND published_version >= 2",
            name=op.f("ck_" + TABLE + "_review"),
        ),
        sa.CheckConstraint(
            "retention_days BETWEEN 1 AND 3650 "
            "AND review_after = age_basis_at + retention_days * INTERVAL '24 hours' "
            "AND approved_at >= review_after "
            "AND isfinite(age_basis_at) AND isfinite(review_after) AND isfinite(approved_at)",
            name=op.f("ck_" + TABLE + "_review_clock"),
        ),
    )
    for kind in ("baseline", "mapping"):
        field = f"{kind}_revision_id"
        op.create_index(
            f"uq_config_approval_{kind}_review",
            TABLE,
            ["tenant_id", field, "review_sha256"],
            unique=True,
            postgresql_where=sa.text(f"{field} IS NOT NULL"),
        )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE audit_events IN SHARE MODE")
    connection.exec_driver_sql(
        "LOCK TABLE retention_configuration_approvals IN ACCESS EXCLUSIVE MODE"
    )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM retention_configuration_approvals) OR EXISTS ("
            "SELECT 1 FROM audit_events WHERE action = :action OR resource_type = :resource)"
        ),
        {"action": ACTION, "resource": RESOURCE},
    ):
        raise RuntimeError("Configuration approval history requires a recovery decision")
    op.drop_table(TABLE)
    op.drop_constraint(POLICY_KEY, POLICY, type_="unique")
