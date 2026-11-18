"""Allow removal of obsolete sensor proof material while retaining lineage."""

import sqlalchemy as sa
from alembic import op

revision = "0024_credential_retention"
down_revision = "0023_browser_session_retention"
branch_labels = None
depends_on = None

CREDENTIAL = "sensor_credentials"
POLICY = "retention_policy_revisions"
RECEIPT = "credential_retention_runs"
PROOF_CHECK = "ck_sensor_credentials_proof_hash_format"
FORMATTED = "token_hash ~ '^[a-f0-9]{64}$' AND key_id ~ '^[a-f0-9]{64}$'"


def upgrade() -> None:
    op.get_bind().execute(sa.text("SET LOCAL lock_timeout = '1s'"))
    op.add_column(POLICY, sa.Column("revoked_credential_days", sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f("ck_retention_policy_revisions_credential_duration"),
        POLICY,
        "revoked_credential_days IS NULL OR revoked_credential_days BETWEEN 1 AND 3650",
    )
    op.create_unique_constraint(
        "uq_retention_policy_credential_days",
        POLICY,
        ["tenant_id", "version", "revoked_credential_days"],
    )
    op.create_table(
        RECEIPT,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cutoff_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("proofs_erased", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id", name=op.f("pk_credential_retention_runs")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.revoked_credential_days",
            ],
            name="fk_credential_retention_policy",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by"],
            ["users.tenant_id", "users.id"],
            name="fk_credential_retention_actor",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "proofs_erased BETWEEN 0 AND 100", name=op.f("ck_credential_retention_runs_batch_size")
        ),
        sa.CheckConstraint(
            "cutoff_at = executed_at - retention_days * INTERVAL '24 hours'",
            name=op.f("ck_credential_retention_runs_cutoff_clock"),
        ),
    )
    op.add_column(CREDENTIAL, sa.Column("proof_erasure_run_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_sensor_credentials_proof_erasure",
        CREDENTIAL,
        RECEIPT,
        ["tenant_id", "proof_erasure_run_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint(op.f(PROOF_CHECK), CREDENTIAL, type_="check")
    op.create_check_constraint(
        op.f(PROOF_CHECK),
        CREDENTIAL,
        "(proof_erasure_run_id IS NULL AND token_hash IS NOT NULL AND key_id IS NOT NULL "
        "AND " + FORMATTED + ") OR "
        "(proof_erasure_run_id IS NOT NULL AND revoked_at IS NOT NULL "
        "AND token_hash IS NULL AND key_id IS NULL)",
    )
    for column in ("token_hash", "key_id"):
        op.alter_column(CREDENTIAL, column, existing_type=sa.String(64), nullable=True)
    op.create_index(
        "ix_sensor_credentials_erasable",
        CREDENTIAL,
        ["tenant_id", "revoked_at", "id"],
        postgresql_where=sa.text("proof_erasure_run_id IS NULL AND revoked_at IS NOT NULL"),
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(sa.text("SET LOCAL lock_timeout = '1s'"))
    connection.execute(
        sa.text(
            "LOCK TABLE credential_retention_runs, retention_policy_revisions, sensor_credentials "
            "IN ACCESS EXCLUSIVE MODE"
        )
    )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM credential_retention_runs) OR EXISTS "
            "(SELECT 1 FROM retention_policy_revisions WHERE revoked_credential_days IS NOT NULL)"
        )
    ):
        raise RuntimeError(
            "Sensor credential retention history requires an explicit recovery decision"
        )
    op.drop_index("ix_sensor_credentials_erasable", table_name=CREDENTIAL)
    for column in ("token_hash", "key_id"):
        op.alter_column(CREDENTIAL, column, existing_type=sa.String(64), nullable=False)
    op.drop_constraint(op.f(PROOF_CHECK), CREDENTIAL, type_="check")
    op.create_check_constraint(op.f(PROOF_CHECK), CREDENTIAL, FORMATTED)
    op.drop_constraint("fk_sensor_credentials_proof_erasure", CREDENTIAL, type_="foreignkey")
    op.drop_column(CREDENTIAL, "proof_erasure_run_id")
    op.drop_table(RECEIPT)
    op.drop_constraint("uq_retention_policy_credential_days", POLICY, type_="unique")
    op.drop_constraint(
        op.f("ck_retention_policy_revisions_credential_duration"), POLICY, type_="check"
    )
    op.drop_column(POLICY, "revoked_credential_days")
