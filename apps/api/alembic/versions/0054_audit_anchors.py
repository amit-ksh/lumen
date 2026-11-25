"""Audit anchors (F9; ADR-0055): signed chain heads written to an object-lock bucket.

Local lab only; independent custody, managed WORM and a timestamp authority stay gated. The
table is append-only: triggers refuse UPDATE, DELETE and TRUNCATE, so a database-side rewrite
cannot quietly erase the record of what was anchored. Downgrade refuses while any anchor exists.
"""

import sqlalchemy as sa
from alembic import op

revision = "0054_audit_anchors"
down_revision = "0053_sensor_certificates"
branch_labels = None
depends_on = None

TABLE = "audit_anchors"
GUARD = "audit_anchors_append_only"


def check(name: str, expression: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(expression, name=op.f(f"ck_{TABLE}_{name}"))


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("anchor_index", sa.Integer(), nullable=False),
        sa.Column("last_sequence", sa.BigInteger(), nullable=False),
        sa.Column("last_hash", sa.String(64), nullable=False),
        sa.Column("previous_anchor_sha256", sa.String(64), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("object_key", sa.String(200), nullable=False),
        sa.Column("object_version", sa.String(200), nullable=False),
        sa.Column("retain_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("anchored_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("signature_key_id", sa.String(16), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name=f"fk_{TABLE}_tenant_id_tenants", ondelete="RESTRICT"
        ),
        sa.UniqueConstraint("tenant_id", "anchor_index", name="uq_audit_anchors_tenant_index"),
        sa.UniqueConstraint("tenant_id", "object_key", name="uq_audit_anchors_tenant_object_key"),
        check("index_positive", "anchor_index >= 1"),
        check("sequence_positive", "last_sequence >= 1"),
        check("hash_format", "last_hash ~ '^[a-f0-9]{64}$'"),
        check("previous_format", "previous_anchor_sha256 ~ '^[a-f0-9]{64}$'"),
        check("payload_format", "payload_sha256 ~ '^[a-f0-9]{64}$'"),
        check("key_id_format", "signature_key_id ~ '^[a-f0-9]{16}$'"),
        check("retention_order", "retain_until > anchored_at"),
    )
    op.execute(
        sa.text(
            f"CREATE FUNCTION {GUARD}() RETURNS trigger AS $$ "
            "BEGIN RAISE EXCEPTION 'audit_anchors is append-only'; END; "
            "$$ LANGUAGE plpgsql"
        )
    )
    op.execute(
        sa.text(
            f"CREATE TRIGGER {GUARD} BEFORE UPDATE OR DELETE ON {TABLE} "
            f"FOR EACH ROW EXECUTE FUNCTION {GUARD}()"
        )
    )
    op.execute(
        sa.text(
            f"CREATE TRIGGER {GUARD}_truncate BEFORE TRUNCATE ON {TABLE} "
            f"FOR EACH STATEMENT EXECUTE FUNCTION {GUARD}()"
        )
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(f"LOCK TABLE {TABLE} IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {TABLE})")):
        raise RuntimeError("Audit anchors exist; downgrade refused")
    op.execute(sa.text(f"DROP TRIGGER {GUARD}_truncate ON {TABLE}"))
    op.execute(sa.text(f"DROP TRIGGER {GUARD} ON {TABLE}"))
    op.drop_table(TABLE)
    op.execute(sa.text(f"DROP FUNCTION {GUARD}()"))
