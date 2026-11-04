"""Hashed browser sessions and shared, short-lived authentication rate budgets."""

import sqlalchemy as sa
from alembic import op

revision = "0003_browser_auth"
down_revision = "0002_audit_chain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "browser_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("user_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("authenticated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("tenant_id", "id", name="uq_browser_sessions_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "token_hash", name="uq_browser_sessions_tenant_token"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_browser_sessions_tenant_user",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "token_hash ~ '^[a-f0-9]{64}$'", name=op.f("ck_browser_sessions_token_hash_format")
        ),
        sa.CheckConstraint(
            "user_version >= 1", name=op.f("ck_browser_sessions_user_version_positive")
        ),
        sa.CheckConstraint(
            "expires_at > created_at AND authenticated_at <= created_at",
            name=op.f("ck_browser_sessions_time_order"),
        ),
    )
    op.create_index(
        "ix_browser_sessions_tenant_user",
        "browser_sessions",
        ["tenant_id", "user_id", "created_at"],
    )
    op.create_index("ix_browser_sessions_expiry", "browser_sessions", ["expires_at"])
    op.create_table(
        "auth_rate_buckets",
        sa.Column("key_hash", sa.String(64), primary_key=True),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "key_hash ~ '^[a-f0-9]{64}$'", name=op.f("ck_auth_rate_buckets_key_hash_format")
        ),
        sa.CheckConstraint("attempts >= 1", name=op.f("ck_auth_rate_buckets_attempts_positive")),
    )
    op.create_index("ix_auth_rate_buckets_expiry", "auth_rate_buckets", ["expires_at"])


def downgrade() -> None:
    raise RuntimeError("Authentication history downgrade is disabled; use reviewed recovery")
