"""Local TOTP factors, recovery codes, login challenges and an OIDC lab (F6; ADR-0052).

Local lab only: customer IdP federation and SAML stay gated. TOTP secrets are sealed with an
F8-resolved key before storage. Downgrade refuses while any factor, recovery code, provider,
external identity or MFA policy exists, because dropping them would silently weaken sign-in.
Login challenges are ephemeral and are dropped.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0052_mfa_oidc"
down_revision = "0051_tenant_lifecycle"
branch_labels = None
depends_on = None

FACTORS = "user_mfa_factors"
RECOVERY = "mfa_recovery_codes"
CHALLENGES = "login_challenges"
PROVIDERS = "tenant_oidc_providers"
IDENTITIES = "user_external_identities"


def tenant_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["tenant_id"],
        ["tenants.id"],
        name=f"fk_{table}_tenant_id_tenants",
        ondelete="RESTRICT",
    )


def user_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["tenant_id", "user_id"],
        ["users.tenant_id", "users.id"],
        name=f"fk_{table}_tenant_user",
        ondelete="RESTRICT",
    )


def check(table: str, name: str, expression: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(expression, name=op.f(f"ck_{table}_{name}"))


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE tenants IN ACCESS EXCLUSIVE MODE")
    op.add_column(
        "tenants",
        sa.Column("mfa_required", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_table(
        FACTORS,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("secret_sealed", sa.String(512), nullable=False),
        sa.Column("last_used_step", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        tenant_fk(FACTORS),
        user_fk(FACTORS),
        sa.UniqueConstraint("tenant_id", "user_id", name="uq_user_mfa_factors_tenant_user"),
        check(FACTORS, "kind", "kind = 'totp'"),
        check(FACTORS, "status", "status IN ('pending','active')"),
        check(FACTORS, "secret_format", "secret_sealed LIKE 'v1.%'"),
        check(FACTORS, "step_nonnegative", "last_used_step IS NULL OR last_used_step >= 0"),
        check(FACTORS, "confirmed", "(status = 'active') = (confirmed_at IS NOT NULL)"),
    )
    op.create_table(
        RECOVERY,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        tenant_fk(RECOVERY),
        user_fk(RECOVERY),
        sa.UniqueConstraint("tenant_id", "code_hash", name="uq_mfa_recovery_codes_tenant_hash"),
        check(RECOVERY, "hash_format", "code_hash ~ '^[a-f0-9]{64}$'"),
    )
    op.create_index("ix_mfa_recovery_codes_user", RECOVERY, ["tenant_id", "user_id"])
    op.create_table(
        PROVIDERS,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("issuer", sa.String(512), nullable=False),
        sa.Column("client_id", sa.String(256), nullable=False),
        sa.Column("client_secret_ref", sa.String(512), nullable=False),
        sa.Column("allowed_domains", postgresql.ARRAY(sa.String(253)), nullable=False),
        sa.Column("groups_claim", sa.String(64), nullable=False),
        sa.Column("role_mapping", postgresql.JSONB(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        tenant_fk(PROVIDERS),
        sa.UniqueConstraint("tenant_id", "id", name="uq_tenant_oidc_providers_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "issuer", name="uq_tenant_oidc_providers_tenant_issuer"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_tenant_oidc_providers_tenant_name"),
        check(PROVIDERS, "name_length", "length(trim(name)) BETWEEN 1 AND 80"),
        check(PROVIDERS, "issuer_length", "length(issuer) BETWEEN 8 AND 512"),
        check(PROVIDERS, "client_id_length", "length(client_id) BETWEEN 1 AND 256"),
        check(PROVIDERS, "secret_ref_length", "length(client_secret_ref) BETWEEN 5 AND 512"),
        check(PROVIDERS, "domain_count", "cardinality(allowed_domains) <= 20"),
        check(PROVIDERS, "role_mapping_type", "jsonb_typeof(role_mapping) = 'object'"),
        check(PROVIDERS, "version_positive", "version >= 1"),
    )
    op.create_table(
        IDENTITIES,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("issuer", sa.String(512), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        tenant_fk(IDENTITIES),
        user_fk(IDENTITIES),
        sa.ForeignKeyConstraint(
            ["tenant_id", "provider_id"],
            [f"{PROVIDERS}.tenant_id", f"{PROVIDERS}.id"],
            name=f"fk_{IDENTITIES}_tenant_provider",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id", "issuer", "subject", name="uq_user_external_identities_tenant_subject"
        ),
        sa.UniqueConstraint(
            "tenant_id", "provider_id", "user_id", name="uq_user_external_identities_one_per_user"
        ),
        check(IDENTITIES, "subject_length", "length(subject) BETWEEN 1 AND 255"),
    )
    op.create_index("ix_user_external_identities_user", IDENTITIES, ["tenant_id", "user_id"])
    op.create_table(
        CHALLENGES,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("purpose", sa.String(8), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=True),
        sa.Column("binding_hash", sa.String(64), nullable=True),
        sa.Column("nonce", sa.String(64), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        tenant_fk(CHALLENGES),
        user_fk(CHALLENGES),
        sa.ForeignKeyConstraint(
            ["tenant_id", "provider_id"],
            [f"{PROVIDERS}.tenant_id", f"{PROVIDERS}.id"],
            name=f"fk_{CHALLENGES}_tenant_provider",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_login_challenges_tenant_id_id"),
        check(CHALLENGES, "purpose", "purpose IN ('mfa','enroll','oidc')"),
        check(CHALLENGES, "token_hash_format", "token_hash ~ '^[a-f0-9]{64}$'"),
        check(CHALLENGES, "attempts_nonnegative", "attempts >= 0"),
        check(CHALLENGES, "time_order", "expires_at > created_at"),
        check(
            CHALLENGES,
            "subject",
            "(purpose = 'oidc' AND provider_id IS NOT NULL AND user_id IS NULL "
            "AND nonce IS NOT NULL AND binding_hash IS NOT NULL) "
            "OR (purpose <> 'oidc' AND provider_id IS NULL AND user_id IS NOT NULL)",
        ),
    )
    op.create_index("ix_login_challenges_expiry", CHALLENGES, ["expires_at"])


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE tenants IN ACCESS EXCLUSIVE MODE")
    for table in (FACTORS, RECOVERY, PROVIDERS, IDENTITIES):
        connection.exec_driver_sql(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
    if any(
        connection.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {table})"))
        for table in (FACTORS, RECOVERY, PROVIDERS, IDENTITIES)
    ) or connection.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM tenants WHERE mfa_required)")):
        raise RuntimeError("MFA or OIDC configuration exists; downgrade refused")
    op.drop_table(CHALLENGES)
    op.drop_table(IDENTITIES)
    op.drop_table(PROVIDERS)
    op.drop_table(RECOVERY)
    op.drop_table(FACTORS)
    op.drop_column("tenants", "mfa_required")
