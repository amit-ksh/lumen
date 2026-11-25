"""Synthetic CMMS, NAC and LLDP file imports: batches, attributes, binding suggestions (F11).

Local lab only; the external gate is open. Adds the retention period column at policy level
(stored and audited; expiry of import data is not built).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0050_external_imports"
down_revision = "0049_signal_evidence_retention"
branch_labels = None
depends_on = None

POLICY = "retention_policy_revisions"
BATCHES = "import_batches"
ATTRIBUTES = "external_asset_attributes"
SUGGESTIONS = "binding_suggestions"
KINDS = "('cmms_assets','nac_endpoints','lldp_neighbors')"


def tenant_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["tenant_id"],
        ["tenants.id"],
        name=f"fk_{table}_tenant_id_tenants",
        ondelete="RESTRICT",
    )


def check(table: str, name: str, expression: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(expression, name=op.f(f"ck_{table}_{name}"))


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(f"LOCK TABLE {POLICY} IN ACCESS EXCLUSIVE MODE")
    op.add_column(POLICY, sa.Column("external_import_days", sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f(f"ck_{POLICY}_external_import_days_duration"),
        POLICY,
        "external_import_days IS NULL OR external_import_days BETWEEN 1 AND 3650",
    )
    op.create_table(
        BATCHES,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("contract_version", sa.Integer(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(9), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("content_rows", postgresql.JSONB(), nullable=False),
        sa.Column("diff", postgresql.JSONB(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("applied_by", sa.Uuid(), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{BATCHES}")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_import_batches_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "kind", "digest", name="uq_import_batches_digest"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_import_batches_creator",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "applied_by"],
            ["users.tenant_id", "users.id"],
            name="fk_import_batches_applier",
            ondelete="RESTRICT",
        ),
        check(BATCHES, "kind", f"kind IN {KINDS}"),
        check(BATCHES, "version", "contract_version = 1"),
        check(BATCHES, "digest", "digest ~ '^[a-f0-9]{64}$'"),
        check(BATCHES, "status", "status IN ('previewed','applied')"),
        check(BATCHES, "row_count", "row_count BETWEEN 1 AND 500"),
        check(
            BATCHES,
            "rows_bound",
            "jsonb_typeof(content_rows) = 'array' AND pg_column_size(content_rows) <= 262144",
        ),
        check(
            BATCHES,
            "diff_bound",
            "jsonb_typeof(diff) = 'object' AND pg_column_size(diff) <= 262144",
        ),
        check(
            BATCHES,
            "applied_shape",
            "(status = 'previewed' AND applied_by IS NULL AND applied_at IS NULL) OR "
            "(status = 'applied' AND applied_by IS NOT NULL AND applied_at IS NOT NULL)",
        ),
        tenant_fk(BATCHES),
    )
    op.create_index("ix_import_batches_tenant_created", BATCHES, ["tenant_id", "created_at", "id"])
    op.create_table(
        ATTRIBUTES,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("source_kind", sa.String(4), nullable=False),
        sa.Column("attribute", sa.String(16), nullable=False),
        sa.Column("qualifier", sa.String(32), server_default=sa.text("''"), nullable=False),
        sa.Column("value", sa.String(64), nullable=False),
        sa.Column("confidence", sa.String(6), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{ATTRIBUTES}")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_external_asset_attributes_tenant_id_id"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_external_asset_attributes_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "batch_id"],
            ["import_batches.tenant_id", "import_batches.id"],
            name="fk_external_asset_attributes_batch",
            ondelete="RESTRICT",
        ),
        check(ATTRIBUTES, "source_kind", "source_kind IN ('cmms','nac','lldp')"),
        check(
            ATTRIBUTES,
            "attribute_shape",
            "(source_kind = 'cmms' AND attribute IN ('model','location_label') AND qualifier = '') "
            "OR (source_kind = 'nac' AND attribute = 'nac_posture' AND qualifier = '') "
            "OR (source_kind = 'lldp' AND attribute = 'lldp_neighbor' "
            "AND length(qualifier) BETWEEN 1 AND 32)",
        ),
        check(ATTRIBUTES, "confidence", "confidence IN ('low','medium','high')"),
        check(ATTRIBUTES, "value_length", "length(value) BETWEEN 1 AND 64"),
        check(
            ATTRIBUTES,
            "interval_order",
            "effective_until IS NULL OR effective_until > effective_from",
        ),
        tenant_fk(ATTRIBUTES),
    )
    op.create_index(
        "uq_external_asset_attributes_current",
        ATTRIBUTES,
        ["tenant_id", "device_id", "attribute", "qualifier"],
        unique=True,
        postgresql_where=sa.text("effective_until IS NULL"),
    )
    op.create_index(
        "ix_external_asset_attributes_device",
        ATTRIBUTES,
        ["tenant_id", "device_id", "effective_from"],
    )
    op.create_table(
        SUGGESTIONS,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("capture_segment_id", sa.Uuid(), nullable=False),
        sa.Column("mac", sa.String(17), nullable=False),
        sa.Column("ip", postgresql.INET(), nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("binding_id", sa.Uuid(), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_rationale", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{SUGGESTIONS}")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_binding_suggestions_tenant_id_id"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "batch_id"],
            ["import_batches.tenant_id", "import_batches.id"],
            name="fk_binding_suggestions_batch",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_binding_suggestions_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_binding_suggestions_segment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "binding_id"],
            ["device_hardware_bindings.tenant_id", "device_hardware_bindings.id"],
            name="fk_binding_suggestions_binding",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "decided_by"],
            ["users.tenant_id", "users.id"],
            name="fk_binding_suggestions_decider",
            ondelete="RESTRICT",
        ),
        check(SUGGESTIONS, "synthetic_mac", "mac ~ '^02(:[0-9a-f]{2}){5}$'"),
        check(SUGGESTIONS, "status", "status IN ('pending','approved','rejected')"),
        check(
            SUGGESTIONS,
            "decision_shape",
            "(status = 'pending' AND binding_id IS NULL AND decided_by IS NULL "
            "AND decided_at IS NULL AND decision_rationale IS NULL) OR "
            "(status = 'approved' AND binding_id IS NOT NULL AND decided_by IS NOT NULL "
            "AND decided_at IS NOT NULL AND length(trim(decision_rationale)) BETWEEN 10 AND 500) "
            "OR (status = 'rejected' AND binding_id IS NULL AND decided_by IS NOT NULL "
            "AND decided_at IS NOT NULL AND length(trim(decision_rationale)) BETWEEN 10 AND 500)",
        ),
        tenant_fk(SUGGESTIONS),
    )
    op.create_index(
        "uq_binding_suggestions_pending",
        SUGGESTIONS,
        ["tenant_id", "capture_segment_id", "mac"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "ix_binding_suggestions_tenant_status",
        SUGGESTIONS,
        ["tenant_id", "status", "created_at", "id"],
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    for table in (BATCHES, ATTRIBUTES, SUGGESTIONS, POLICY):
        connection.exec_driver_sql(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
    blockers = (
        f"SELECT 1 FROM {BATCHES}",
        f"SELECT 1 FROM {ATTRIBUTES}",
        f"SELECT 1 FROM {SUGGESTIONS}",
        f"SELECT 1 FROM {POLICY} WHERE external_import_days IS NOT NULL",
    )
    if any(connection.scalar(sa.text(f"SELECT EXISTS ({query})")) for query in blockers):
        raise RuntimeError("Imported data or its retention period require a recovery decision")
    op.drop_table(SUGGESTIONS)
    op.drop_table(ATTRIBUTES)
    op.drop_table(BATCHES)
    op.drop_constraint(op.f(f"ck_{POLICY}_external_import_days_duration"), POLICY, type_="check")
    op.drop_column(POLICY, "external_import_days")
