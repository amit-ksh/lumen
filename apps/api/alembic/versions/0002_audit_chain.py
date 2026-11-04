"""Tenant-serialized audit heads and append-only application event storage."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_audit_chain"
down_revision = "0001_tenancy_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_heads",
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("last_sequence", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "last_hash", sa.String(64), nullable=False, server_default=sa.text("repeat('0',64)")
        ),
        sa.CheckConstraint("last_sequence >= 0", name=op.f("ck_audit_heads_sequence_nonnegative")),
        sa.CheckConstraint("last_hash ~ '^[a-f0-9]{64}$'", name=op.f("ck_audit_heads_hash_format")),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("sequence", sa.BigInteger(), nullable=False),
        sa.Column("encoding_version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("actor_type", sa.String(8), nullable=False),
        sa.Column("user_actor_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("resource_type", sa.String(48), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("metadata", JSONB(), nullable=False),
        sa.Column("previous_hash", sa.String(64), nullable=False),
        sa.Column("entry_hash", sa.String(64), nullable=False),
        sa.UniqueConstraint("tenant_id", "id", name="uq_audit_events_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "sequence", name="uq_audit_events_tenant_sequence"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_actor_id"],
            ["users.tenant_id", "users.id"],
            name="fk_audit_events_tenant_user",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("sequence >= 1", name=op.f("ck_audit_events_sequence_positive")),
        sa.CheckConstraint("encoding_version = 1", name=op.f("ck_audit_events_encoding_version")),
        sa.CheckConstraint(
            "previous_hash ~ '^[a-f0-9]{64}$' AND entry_hash ~ '^[a-f0-9]{64}$'",
            name=op.f("ck_audit_events_hash_format"),
        ),
        sa.CheckConstraint(
            "(actor_type = 'user' AND user_actor_id IS NOT NULL) OR "
            "(actor_type = 'system' AND user_actor_id IS NULL)",
            name=op.f("ck_audit_events_actor_consistency"),
        ),
        sa.CheckConstraint(
            "action ~ '^[a-z][a-z0-9_.]{0,63}$'", name=op.f("ck_audit_events_action_format")
        ),
        sa.CheckConstraint(
            "resource_type ~ '^[a-z][a-z0-9_]{0,47}$'",
            name=op.f("ck_audit_events_resource_type_format"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(metadata) = 'object' AND octet_length(metadata::text) <= 2048",
            name=op.f("ck_audit_events_metadata_bound"),
        ),
    )
    op.create_index("ix_audit_events_tenant_id", "audit_events", ["tenant_id"])
    # Upgrade existing tenants without modifying their users or source records.
    op.execute(sa.text("INSERT INTO audit_heads (tenant_id) SELECT id FROM tenants"))


def downgrade() -> None:
    raise RuntimeError("Audit history downgrade is disabled; use a reviewed recovery workflow")
