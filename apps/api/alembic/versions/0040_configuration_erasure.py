"""Retain typed historical revision headers and durable erasure commitments."""

import sqlalchemy as sa
from alembic import op

revision = "0040_configuration_erasure"
down_revision = "0039_config_retention_approval"
branch_labels = None
depends_on = None

TABLE = "retention_configuration_erasures"
APPROVALS = "retention_configuration_approvals"
ACTION = "retention.configuration_revision_erased"
RESOURCE = "configuration_revision_erasure"
KINDS = ("baseline", "mapping")
FIELDS = {
    "baseline": ("rationale",),
    "mapping": ("address", "identity_confidence", "rationale"),
}
SHAPES = {
    "baseline": (
        "(erasure_id IS NULL AND rationale IS NOT NULL) OR "
        "(erasure_id IS NOT NULL AND rationale IS NULL AND connection_byte_limit IS NULL "
        "AND peer_count = 0 AND service_count = 0)"
    ),
    "mapping": (
        "(erasure_id IS NULL AND address IS NOT NULL AND identity_confidence IS NOT NULL "
        "AND rationale IS NOT NULL) OR (erasure_id IS NOT NULL AND address IS NULL "
        "AND identity_confidence IS NULL AND rationale IS NULL)"
    ),
}
TYPED = "(baseline_revision_id IS NULL) <> (mapping_revision_id IS NULL)"
DIGESTS = "plan_sha256 ~ '^[0-9a-f]{64}$' AND publication_sha256 ~ '^[0-9a-f]{64}$'"
WINDOW = (
    "isfinite(erased_at) AND ((selection_start IS NULL AND selection_until IS NULL) OR "
    "(selection_start IS NOT NULL AND selection_until IS NOT NULL AND "
    "isfinite(selection_start) AND isfinite(selection_until) AND "
    "selection_start < selection_until AND selection_until <= erased_at))"
)
COUNTS = (
    "removed_peer_rows BETWEEN 0 AND 100 AND removed_service_rows BETWEEN 0 AND 100 "
    "AND (mapping_revision_id IS NULL OR (removed_peer_rows = 0 AND removed_service_rows = 0))"
)


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    for kind in KINDS:
        revisions, field = f"{kind}_revisions", f"{kind}_revision_id"
        op.add_column(revisions, sa.Column("erasure_id", sa.Uuid(), nullable=True))
        for column in FIELDS[kind]:
            op.alter_column(revisions, column, nullable=True)
        op.create_check_constraint(op.f(f"ck_{revisions}_erasure_shape"), revisions, SHAPES[kind])
        op.create_unique_constraint(
            f"uq_{kind}_revision_erasure", revisions, ["tenant_id", "id", "erasure_id"]
        )
        op.create_unique_constraint(
            f"uq_config_approval_{kind}_target", APPROVALS, ["tenant_id", "id", field]
        )
    op.create_table(
        TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("approval_id", sa.Uuid(), nullable=False),
        sa.Column("baseline_revision_id", sa.Uuid(), nullable=True),
        sa.Column("mapping_revision_id", sa.Uuid(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("audit_id", sa.Uuid(), nullable=False),
        sa.Column("audit_action", sa.String(64), nullable=False, server_default=ACTION),
        sa.Column("audit_resource_type", sa.String(48), nullable=False, server_default=RESOURCE),
        sa.Column("erased_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("selection_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("selection_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("plan_sha256", sa.String(64), nullable=False),
        sa.Column("publication_sha256", sa.String(64), nullable=False),
        sa.Column("removed_peer_rows", sa.Integer(), nullable=False),
        sa.Column("removed_service_rows", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "id", name=op.f(f"pk_{TABLE}")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "audit_id", "actor_id", "audit_resource_type", "id", "audit_action"],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_config_erasure_audit",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(TYPED, name=op.f(f"ck_{TABLE}_typed_revision")),
        sa.CheckConstraint(DIGESTS, name=op.f(f"ck_{TABLE}_digests")),
        sa.CheckConstraint(WINDOW, name=op.f(f"ck_{TABLE}_window")),
        sa.CheckConstraint(COUNTS, name=op.f(f"ck_{TABLE}_counts")),
        sa.CheckConstraint(
            f"audit_action = '{ACTION}' AND audit_resource_type = '{RESOURCE}'",
            name=op.f(f"ck_{TABLE}_audit_binding"),
        ),
    )
    for kind in KINDS:
        revisions, field = f"{kind}_revisions", f"{kind}_revision_id"
        op.create_unique_constraint(
            f"uq_config_erasure_{kind}_target", TABLE, ["tenant_id", "id", field]
        )
        op.create_foreign_key(
            f"fk_config_erasure_{kind}_approval",
            TABLE,
            APPROVALS,
            ["tenant_id", "approval_id", field],
            ["tenant_id", "id", field],
            ondelete="RESTRICT",
        )
        op.create_foreign_key(
            f"fk_config_erasure_{kind}_header",
            TABLE,
            revisions,
            ["tenant_id", field, "id"],
            ["tenant_id", "id", "erasure_id"],
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        )
        op.create_foreign_key(
            f"fk_{kind}_revision_erasure",
            revisions,
            TABLE,
            ["tenant_id", "erasure_id", "id"],
            ["tenant_id", "id", field],
            ondelete="RESTRICT",
        )
    op.create_index(
        "ix_config_erasure_selection_window",
        TABLE,
        ["tenant_id", "selection_until"],
        postgresql_where=sa.text("selection_start IS NOT NULL"),
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE audit_events IN SHARE MODE")
    connection.exec_driver_sql(
        "LOCK TABLE retention_configuration_erasures, baseline_revisions, mapping_revisions "
        "IN ACCESS EXCLUSIVE MODE"
    )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM retention_configuration_erasures) OR EXISTS ("
            "SELECT 1 FROM audit_events WHERE action = :action OR resource_type = :resource) "
            "OR EXISTS (SELECT 1 FROM baseline_revisions WHERE erasure_id IS NOT NULL) "
            "OR EXISTS (SELECT 1 FROM mapping_revisions WHERE erasure_id IS NOT NULL)"
        ),
        {"action": ACTION, "resource": RESOURCE},
    ):
        raise RuntimeError("Erased configuration history requires a recovery decision")
    for kind in KINDS:
        op.drop_constraint(f"fk_{kind}_revision_erasure", f"{kind}_revisions", type_="foreignkey")
    op.drop_table(TABLE)
    for kind in KINDS:
        revisions = f"{kind}_revisions"
        op.drop_constraint(f"uq_config_approval_{kind}_target", APPROVALS, type_="unique")
        op.drop_constraint(f"uq_{kind}_revision_erasure", revisions, type_="unique")
        op.drop_constraint(op.f(f"ck_{revisions}_erasure_shape"), revisions, type_="check")
        for column in FIELDS[kind]:
            op.alter_column(revisions, column, nullable=False)
        op.drop_column(revisions, "erasure_id")
