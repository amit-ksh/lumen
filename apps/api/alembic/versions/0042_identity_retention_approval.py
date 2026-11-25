"""Bind identity retention consent to its root, policy duration and audit."""

import sqlalchemy as sa
from alembic import op

revision = "0042_identity_retention_approval"
down_revision = "0041_identity_retention"
branch_labels = None
depends_on = None

TABLE = "retention_identity_approvals"
POLICY = "retention_policy_revisions"
ACTION = "retention.identity_approved"
RESOURCE = "identity_retention_approval"
POLICY_KEYS = (
    ("uq_retention_policy_device_identity_days", "archived_device_days"),
    ("uq_retention_policy_source_identity_days", "completed_source_identity_days"),
)


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    for name, days in POLICY_KEYS:
        op.create_unique_constraint(name, POLICY, ["tenant_id", "version", days])
    op.create_table(
        TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("source_session_id", sa.Uuid(), nullable=True),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("archived_device_days", sa.Integer(), nullable=True),
        sa.Column("completed_source_identity_days", sa.Integer(), nullable=True),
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
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_identity_approval_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "source_session_id"],
            ["source_sessions.tenant_id", "source_sessions.id"],
            name="fk_identity_approval_source",
            ondelete="RESTRICT",
        ),
        *(
            sa.ForeignKeyConstraint(
                ["tenant_id", "policy_version", days],
                [f"{POLICY}.tenant_id", f"{POLICY}.version", f"{POLICY}.{days}"],
                name=f"fk_identity_approval_{kind}_policy",
                ondelete="RESTRICT",
            )
            for kind, (_, days) in zip(("device", "source"), POLICY_KEYS, strict=True)
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_identity_approval_actor",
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
            name="fk_identity_approval_audit",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "(kind = 'device' AND device_id IS NOT NULL AND archived_device_days IS NOT NULL "
            "AND source_session_id IS NULL AND completed_source_identity_days IS NULL) OR "
            "(kind = 'source' AND source_session_id IS NOT NULL "
            "AND completed_source_identity_days IS NOT NULL "
            "AND device_id IS NULL AND archived_device_days IS NULL)",
            name=op.f(f"ck_{TABLE}_identity_kind"),
        ),
        sa.CheckConstraint(
            f"audit_action = '{ACTION}' AND audit_resource_type = '{RESOURCE}'",
            name=op.f(f"ck_{TABLE}_audit_binding"),
        ),
        sa.CheckConstraint(
            "review_sha256 ~ '^[0-9a-f]{64}$'",
            name=op.f(f"ck_{TABLE}_review"),
        ),
        sa.CheckConstraint(
            "review_after = age_basis_at + "
            "COALESCE(archived_device_days, completed_source_identity_days) * INTERVAL '24 hours' "
            "AND approved_at >= review_after "
            "AND isfinite(age_basis_at) AND isfinite(review_after) AND isfinite(approved_at)",
            name=op.f(f"ck_{TABLE}_review_clock"),
        ),
    )
    for kind, field in (("device", "device_id"), ("source", "source_session_id")):
        op.create_index(
            f"uq_identity_approval_{kind}_review",
            TABLE,
            ["tenant_id", field, "review_sha256"],
            unique=True,
            postgresql_where=sa.text(f"{field} IS NOT NULL"),
        )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE audit_events IN SHARE MODE")
    connection.exec_driver_sql(f"LOCK TABLE {TABLE} IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(
        sa.text(
            f"SELECT EXISTS (SELECT 1 FROM {TABLE}) OR EXISTS ("
            "SELECT 1 FROM audit_events WHERE action = :action OR resource_type = :resource)"
        ),
        {"action": ACTION, "resource": RESOURCE},
    ):
        raise RuntimeError("Identity approval history requires a recovery decision")
    op.drop_table(TABLE)
    for name, _ in POLICY_KEYS:
        op.drop_constraint(name, POLICY, type_="unique")
