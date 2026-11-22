"""Bind exact positive-evidence erasure authority, plan and tenant audit."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0036_positive_evidence_erasure"
down_revision = "0035_network_grouping_expiry"
branch_labels = None
depends_on = None

RUN = "positive_evidence_erasure_runs"
ACTION = "retention.positive_evidence_erasure_authorized"
RESOURCE = "positive_evidence_erasure"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.create_table(
        RUN,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("expiry_id", sa.Uuid(), nullable=False),
        sa.Column("authorized_by", sa.Uuid(), nullable=False),
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("audit_id", sa.Uuid(), nullable=False),
        sa.Column("audit_action", sa.String(64), server_default=ACTION, nullable=False),
        sa.Column("audit_resource_type", sa.String(48), server_default=RESOURCE, nullable=False),
        sa.Column("plan_sha256", sa.String(64), nullable=False),
        sa.Column("retained_sha256", sa.String(64), nullable=False),
        sa.Column("phase_manifest", JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id", name=op.f("pk_" + RUN)),
        sa.UniqueConstraint("tenant_id", "expiry_id", name="uq_positive_erasure_expiry"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "expiry_id"],
            ["positive_evidence_expiries.tenant_id", "positive_evidence_expiries.id"],
            name="fk_positive_erasure_expiry",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "authorized_by"],
            ["users.tenant_id", "users.id"],
            name="fk_positive_erasure_actor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "audit_id", "authorized_by", "audit_resource_type", "id", "audit_action"],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_positive_erasure_audit",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            f"audit_action = '{ACTION}' AND audit_resource_type = '{RESOURCE}'",
            name=op.f("ck_" + RUN + "_audit_type"),
        ),
        sa.CheckConstraint(
            "plan_sha256 ~ '^[0-9a-f]{64}$' AND retained_sha256 ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_" + RUN + "_plan_digests"),
        ),
        sa.CheckConstraint("isfinite(authorized_at)", name=op.f("ck_" + RUN + "_clock")),
        sa.CheckConstraint(
            "CASE WHEN jsonb_typeof(phase_manifest) = 'array' "
            "THEN jsonb_array_length(phase_manifest) = 12 ELSE false END "
            "AND octet_length(phase_manifest::text) <= 4096",
            name=op.f("ck_" + RUN + "_phase_shape"),
        ),
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(
        "LOCK TABLE audit_events, positive_evidence_erasure_runs IN SHARE MODE"
    )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM positive_evidence_erasure_runs) OR EXISTS ("
            "SELECT 1 FROM audit_events WHERE action = :action OR resource_type = :resource)"
        ),
        {"action": ACTION, "resource": RESOURCE},
    ):
        raise RuntimeError("Positive evidence erasure authority requires a recovery decision")
    op.drop_table(RUN)
