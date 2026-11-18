"""Store explicit browser-session retention approvals and bounded cleanup receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0023_browser_session_retention"
down_revision = "0022_retention_source_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().execute(sa.text("SET LOCAL lock_timeout = '1s'"))
    op.add_column("retention_policy_revisions", sa.Column("expired_session_days", sa.Integer()))
    op.create_check_constraint(
        op.f("ck_retention_policy_revisions_session_duration"),
        "retention_policy_revisions",
        "expired_session_days IS NULL OR expired_session_days BETWEEN 1 AND 3650",
    )
    op.create_unique_constraint(
        "uq_retention_policy_session_days",
        "retention_policy_revisions",
        ["tenant_id", "version", "expired_session_days"],
    )
    op.create_index(
        "ix_browser_sessions_retention",
        "browser_sessions",
        ["tenant_id", sa.text("greatest(expires_at, revoked_at)"), "id"],
    )
    op.create_table(
        "session_retention_runs",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cutoff_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sessions_removed", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id", name=op.f("pk_session_retention_runs")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.expired_session_days",
            ],
            name="fk_session_retention_policy",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_session_retention_actor",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "sessions_removed BETWEEN 0 AND 100", name=op.f("ck_session_retention_runs_batch_size")
        ),
        sa.CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name=op.f("ck_session_retention_runs_cutoff_clock"),
        ),
    )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("SET LOCAL lock_timeout = '1s'"))
    conn.execute(
        sa.text(
            "LOCK TABLE session_retention_runs, retention_policy_revisions IN ACCESS EXCLUSIVE MODE"
        )
    )
    configured = conn.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM session_retention_runs) OR EXISTS "
            "(SELECT 1 FROM retention_policy_revisions WHERE expired_session_days IS NOT NULL)"
        )
    )
    if configured:
        raise RuntimeError(
            "Browser session retention history requires an explicit recovery decision"
        )
    op.drop_table("session_retention_runs")
    op.drop_index("ix_browser_sessions_retention", table_name="browser_sessions")
    op.drop_constraint("uq_retention_policy_session_days", "retention_policy_revisions")
    op.drop_constraint(
        op.f("ck_retention_policy_revisions_session_duration"), "retention_policy_revisions"
    )
    op.drop_column("retention_policy_revisions", "expired_session_days")
