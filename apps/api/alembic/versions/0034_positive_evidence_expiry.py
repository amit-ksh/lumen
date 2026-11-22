"""Preserve reviewed positive-evidence approval scope and stable parent identities."""

import sqlalchemy as sa
from alembic import op

revision = "0034_positive_evidence_expiry"
down_revision = "0033_positive_evidence_policy"
branch_labels = None
depends_on = None

POLICY = "retention_policy_revisions"
DAYS = "uq_retention_policy_positive_days"
RUN = "positive_evidence_expiries"
SOURCE = "positive_evidence_expiry_sources"
CASE = "positive_evidence_expiry_cases"
REVIEW_SOURCE = "fk_positive_expiry_review_source"
ACTION = "retention.positive_evidence_approved"
RESOURCE = "positive_evidence_expiry"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.create_unique_constraint(DAYS, POLICY, ["tenant_id", "version", "positive_evidence_days"])
    op.create_table(
        RUN,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("review_source_id", sa.Uuid(), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("audit_id", sa.Uuid(), nullable=False),
        sa.Column("audit_action", sa.String(64), server_default=ACTION, nullable=False),
        sa.Column("audit_resource_type", sa.String(48), server_default=RESOURCE, nullable=False),
        sa.Column("component_sha256", sa.String(64), nullable=False),
        sa.Column("age_basis_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("eligible_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_count", sa.Integer(), nullable=False),
        sa.Column("case_count", sa.Integer(), nullable=False),
        sa.Column("alert_count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id", name=op.f("pk_" + RUN)),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_positive_expiry_actor",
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
            name="fk_positive_expiry_audit",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [POLICY + ".tenant_id", POLICY + ".version", POLICY + ".positive_evidence_days"],
            name="fk_positive_expiry_policy",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            f"audit_action = '{ACTION}' AND audit_resource_type = '{RESOURCE}'",
            name=op.f("ck_" + RUN + "_approval_audit_type"),
        ),
        sa.CheckConstraint(
            "component_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_" + RUN + "_component_digest")
        ),
        sa.CheckConstraint(
            "retention_days BETWEEN 1 AND 3650 "
            "AND eligible_at = age_basis_at + retention_days * INTERVAL '24 hours' "
            "AND approved_at >= eligible_at "
            "AND isfinite(age_basis_at) AND isfinite(eligible_at) AND isfinite(approved_at)",
            name=op.f("ck_" + RUN + "_approval_clock"),
        ),
        sa.CheckConstraint(
            "source_count BETWEEN 1 AND 10000 AND case_count BETWEEN 1 AND alert_count "
            "AND alert_count BETWEEN 1 AND 10000 "
            "AND source_count + case_count + alert_count <= 10000",
            name=op.f("ck_" + RUN + "_review_counts"),
        ),
    )
    op.create_table(
        SOURCE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("source_session_id", sa.Uuid(), nullable=False),
        sa.Column("expiry_id", sa.Uuid(), nullable=False),
        sa.Column("completion_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "source_session_id", name=op.f("pk_" + SOURCE)),
        sa.UniqueConstraint(
            "tenant_id", "expiry_id", "source_session_id", name="uq_positive_expiry_source"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "expiry_id"],
            [RUN + ".tenant_id", RUN + ".id"],
            name="fk_positive_expiry_source_operation",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "completion_id", "source_session_id"],
            [
                "source_completions.tenant_id",
                "source_completions.id",
                "source_completions.source_session_id",
            ],
            name="fk_positive_expiry_source_completion",
            ondelete="RESTRICT",
        ),
    )
    op.create_table(
        CASE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("expiry_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False, server_default="network"),
        sa.PrimaryKeyConstraint("tenant_id", "incident_id", name=op.f("pk_" + CASE)),
        sa.ForeignKeyConstraint(
            ["tenant_id", "expiry_id"],
            [RUN + ".tenant_id", RUN + ".id"],
            name="fk_positive_expiry_case_operation",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "kind", "incident_id"],
            [
                "investigation_retirements.tenant_id",
                "investigation_retirements.kind",
                "investigation_retirements.incident_id",
            ],
            name="fk_positive_expiry_case_retirement",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("kind = 'network'", name=op.f("ck_" + CASE + "_network_only")),
    )
    op.create_index(
        "ix_positive_expiry_cases_operation", CASE, ["tenant_id", "expiry_id", "incident_id"]
    )
    # The operation and its selected source are inserted together before commit.
    op.create_foreign_key(
        REVIEW_SOURCE,
        RUN,
        SOURCE,
        ["tenant_id", "id", "review_source_id"],
        ["tenant_id", "expiry_id", "source_session_id"],
        deferrable=True,
        initially="DEFERRED",
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE audit_events IN SHARE MODE")
    connection.exec_driver_sql(
        "LOCK TABLE positive_evidence_expiries, positive_evidence_expiry_sources, "
        "positive_evidence_expiry_cases IN ACCESS EXCLUSIVE MODE"
    )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM positive_evidence_expiries) OR EXISTS ("
            "SELECT 1 FROM audit_events "
            "WHERE action = :action OR resource_type = :resource)"
        ),
        {"action": ACTION, "resource": RESOURCE},
    ):
        raise RuntimeError("Positive evidence expiry history requires a recovery decision")
    op.drop_constraint(REVIEW_SOURCE, RUN, type_="foreignkey")
    op.drop_table(CASE)
    op.drop_table(SOURCE)
    op.drop_table(RUN)
    op.drop_constraint(DAYS, POLICY, type_="unique")
