"""Sensor client certificates for the mTLS lab and the AES-GCM TOTP seal format (F7; ADR-0053).

Local lab only: customer PKI, HSM custody and OCSP/CRL distribution stay gated. A certificate
row carries fingerprint, serial, validity and state; tenant and sensor authority come from the
row, never from the certificate subject. The MFA seal check also admits the `v2.` AES-GCM
format. Downgrade refuses while any certificate exists (revocation history would be lost) or
any factor is sealed in the `v2.` format (the older code could not read it).
"""

import sqlalchemy as sa
from alembic import op

revision = "0053_sensor_certificates"
down_revision = "0052_mfa_oidc"
branch_labels = None
depends_on = None

TABLE = "sensor_certificates"
FACTORS = "user_mfa_factors"


def check(name: str, expression: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(expression, name=op.f(f"ck_{TABLE}_{name}"))


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("sensor_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("serial", sa.String(40), nullable=False),
        sa.Column("key_algorithm", sa.String(16), nullable=False),
        sa.Column("not_before", sa.DateTime(timezone=True), nullable=False),
        sa.Column("not_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("issued_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("revocation_reason", sa.String(500), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=f"fk_{TABLE}_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id"],
            ["sensors.tenant_id", "sensors.id"],
            name="fk_sensor_certificates_tenant_sensor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "issued_by_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_sensor_certificates_tenant_issuer",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "revoked_by_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_sensor_certificates_tenant_revoker",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_sensor_certificates_tenant_id_id"),
        sa.UniqueConstraint("fingerprint", name="uq_sensor_certificates_fingerprint"),
        sa.UniqueConstraint("serial", name="uq_sensor_certificates_serial"),
        check("fingerprint_format", "fingerprint ~ '^[a-f0-9]{64}$'"),
        check("serial_format", "serial ~ '^[a-f0-9]{1,40}$'"),
        check("validity_order", "not_after > not_before"),
        check("state", "state IN ('active','revoked')"),
        check(
            "revocation_consistency",
            "(state = 'active' AND revoked_at IS NULL AND revoked_by_user_id IS NULL "
            "AND revocation_reason IS NULL) OR "
            "(state = 'revoked' AND revoked_at IS NOT NULL AND revoked_by_user_id IS NOT NULL "
            "AND revocation_reason IS NOT NULL "
            "AND length(trim(revocation_reason)) BETWEEN 10 AND 500)",
        ),
    )
    op.create_index(
        "ix_sensor_certificates_sensor", TABLE, ["tenant_id", "sensor_id", "created_at", "id"]
    )
    connection.exec_driver_sql(f"LOCK TABLE {FACTORS} IN ACCESS EXCLUSIVE MODE")
    op.drop_constraint(op.f(f"ck_{FACTORS}_secret_format"), FACTORS, type_="check")
    op.create_check_constraint(
        op.f(f"ck_{FACTORS}_secret_format"),
        FACTORS,
        "secret_sealed LIKE 'v1.%' OR secret_sealed LIKE 'v2.%'",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(f"LOCK TABLE {TABLE} IN ACCESS EXCLUSIVE MODE")
    connection.exec_driver_sql(f"LOCK TABLE {FACTORS} IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {TABLE})")):
        raise RuntimeError("Sensor certificates exist; downgrade refused")
    if connection.scalar(
        sa.text(f"SELECT EXISTS (SELECT 1 FROM {FACTORS} WHERE secret_sealed LIKE 'v2.%')")
    ):
        raise RuntimeError("AES-GCM sealed MFA factors exist; downgrade refused")
    op.drop_table(TABLE)
    op.drop_constraint(op.f(f"ck_{FACTORS}_secret_format"), FACTORS, type_="check")
    op.create_check_constraint(
        op.f(f"ck_{FACTORS}_secret_format"), FACTORS, "secret_sealed LIKE 'v1.%'"
    )
