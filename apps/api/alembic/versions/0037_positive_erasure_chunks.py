"""Journal each committed bounded positive-evidence erasure chunk."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0037_positive_erasure_chunks"
down_revision = "0036_positive_evidence_erasure"
branch_labels = None
depends_on = None

TABLE = "positive_erasure_chunks"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.create_table(
        TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("erasure_id", sa.Uuid(), nullable=False),
        sa.Column("step", sa.BigInteger(), nullable=False),
        sa.Column("phase", sa.Integer(), nullable=False),
        sa.Column("removed_rows", sa.Integer(), nullable=False),
        sa.Column("prefix_rows", sa.BigInteger(), nullable=False),
        sa.Column("prefix_sha256", sa.String(64), nullable=False),
        sa.Column("finished_phase", sa.Boolean(), nullable=False),
        sa.Column("initial_seal", JSONB(none_as_null=True), nullable=True),
        sa.Column("audit_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "erasure_id", "step", name=op.f("pk_" + TABLE)),
        sa.ForeignKeyConstraint(
            ["tenant_id", "erasure_id"],
            ["positive_evidence_erasure_runs.tenant_id", "positive_evidence_erasure_runs.id"],
            name="fk_positive_chunk_authorization",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "audit_id"],
            ["audit_events.tenant_id", "audit_events.id"],
            name="fk_positive_chunk_audit",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "audit_id", name="uq_positive_chunk_audit"),
        sa.CheckConstraint(
            "step > 0 AND phase BETWEEN 0 AND 11 AND removed_rows BETWEEN 0 AND 500 "
            "AND prefix_rows >= removed_rows",
            name=op.f("ck_" + TABLE + "_progress_shape"),
        ),
        sa.CheckConstraint(
            "prefix_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_" + TABLE + "_prefix_digest")
        ),
        sa.CheckConstraint(
            "(step = 1) = (initial_seal IS NOT NULL) "
            "AND (initial_seal IS NULL OR (jsonb_typeof(initial_seal) = 'object' "
            "AND octet_length(initial_seal::text) <= 2097152))",
            name=op.f("ck_" + TABLE + "_initial_seal"),
        ),
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE audit_events, positive_erasure_chunks IN SHARE MODE")
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM positive_erasure_chunks) OR EXISTS ("
            "SELECT 1 FROM audit_events WHERE action = 'retention.positive_erasure_chunk' "
            "OR resource_type = 'positive_erasure_chunk')"
        )
    ):
        raise RuntimeError("Positive evidence removal progress requires a recovery decision")
    op.drop_table(TABLE)
