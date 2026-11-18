"""Store explicit source-retention approvals and durable expiry state, disabled by default."""

import sqlalchemy as sa
from alembic import op

revision = "0021_retention_state"
down_revision = "0020_note_formats"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "retention_policy_revisions",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("completed_source_days", sa.Integer(), nullable=True),
        sa.Column("rationale", sa.String(500), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "version", name=op.f("pk_retention_policy_revisions")),
        sa.UniqueConstraint(
            "tenant_id", "version", "completed_source_days", name="uq_retention_policy_duration"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_retention_policy_revisions_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_retention_policy_actor",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "version BETWEEN 1 AND 2147483647",
            name=op.f("ck_retention_policy_revisions_version_range"),
        ),
        sa.CheckConstraint(
            "completed_source_days IS NULL OR completed_source_days BETWEEN 1 AND 3650",
            name=op.f("ck_retention_policy_revisions_duration"),
        ),
        sa.CheckConstraint(
            "length(rationale) BETWEEN 10 AND 500 AND rationale = btrim(rationale) "
            "AND rationale !~ '[[:cntrl:]]'",
            name=op.f("ck_retention_policy_revisions_rationale"),
        ),
    )
    counters = (
        "anchors_removed",
        "evaluations_removed",
        "tasks_removed",
        "results_removed",
        "admissions_removed",
        "candidates_removed",
        "jobs_removed",
        "batches_removed",
        "events_removed",
    )
    op.create_table(
        "retention_runs",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column("source_session_id", sa.Uuid(), nullable=False),
        sa.Column("completion_id", sa.Uuid(), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("source_ready_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("eligible_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fenced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(16), server_default="pending", nullable=False),
        sa.Column("phase", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_token", sa.Uuid(), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(32), nullable=True),
        *(
            sa.Column(name, sa.BigInteger(), server_default=sa.text("0"), nullable=False)
            for name in counters
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name=op.f("pk_retention_runs")),
        sa.UniqueConstraint("tenant_id", "source_session_id", name="uq_retention_run_source"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "source_session_id"],
            ["source_sessions.tenant_id", "source_sessions.id"],
            name="fk_retention_run_source",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "completion_id", "source_session_id"],
            [
                "source_completions.tenant_id",
                "source_completions.id",
                "source_completions.source_session_id",
            ],
            name="fk_retention_run_completion",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.completed_source_days",
            ],
            name="fk_retention_run_policy_duration",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_retention_run_actor",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_retention_runs_version_positive")),
        sa.CheckConstraint(
            "retention_days BETWEEN 1 AND 3650", name=op.f("ck_retention_runs_duration")
        ),
        sa.CheckConstraint(
            "eligible_after = source_ready_at + retention_days * INTERVAL '24 hours' "
            "AND fenced_at >= eligible_after",
            name=op.f("ck_retention_runs_expiry_clock"),
        ),
        sa.CheckConstraint(
            "available_at >= fenced_at", name=op.f("ck_retention_runs_availability_clock")
        ),
        sa.CheckConstraint(
            "finished_at IS NULL OR finished_at >= fenced_at",
            name=op.f("ck_retention_runs_finish_clock"),
        ),
        sa.CheckConstraint(
            "phase BETWEEN 0 AND 9 AND (state = 'done') = (phase = 9)",
            name=op.f("ck_retention_runs_phase"),
        ),
        sa.CheckConstraint(
            "state IN ('pending','leased','done','failed')",
            name=op.f("ck_retention_runs_queue_state"),
        ),
        sa.CheckConstraint(
            "attempts BETWEEN 0 AND 10", name=op.f("ck_retention_runs_attempt_bound")
        ),
        sa.CheckConstraint(
            "(state = 'leased' AND lease_token IS NOT NULL AND lease_until IS NOT NULL "
            "AND attempts > 0) OR (state <> 'leased' AND lease_token IS NULL "
            "AND lease_until IS NULL)",
            name=op.f("ck_retention_runs_lease_shape"),
        ),
        sa.CheckConstraint(
            "(state = 'done') = (finished_at IS NOT NULL)",
            name=op.f("ck_retention_runs_finish_shape"),
        ),
        sa.CheckConstraint(
            "error_code IS NULL OR error_code IN ('evaluation_failed','lease_attempts_exhausted')",
            name=op.f("ck_retention_runs_safe_error"),
        ),
        sa.CheckConstraint(
            "state <> 'failed' OR error_code IS NOT NULL",
            name=op.f("ck_retention_runs_failed_reason"),
        ),
        *(
            sa.CheckConstraint(f"{name} >= 0", name=op.f(f"ck_retention_runs_{name}_nonnegative"))
            for name in counters
        ),
    )
    op.create_index(
        "ix_retention_runs_ready",
        "retention_runs",
        ["tenant_id", "state", "available_at", "fenced_at", "id"],
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(sa.text("SET LOCAL lock_timeout = '1s'"))
    connection.execute(
        sa.text("LOCK TABLE retention_policy_revisions, retention_runs IN ACCESS EXCLUSIVE MODE")
    )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM retention_policy_revisions) "
            "OR EXISTS (SELECT 1 FROM retention_runs)"
        )
    ):
        raise RuntimeError(
            "Retention approvals and expiry state require explicit review before downgrade"
        )
    op.drop_table("retention_runs")
    op.drop_table("retention_policy_revisions")
