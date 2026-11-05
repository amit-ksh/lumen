"""immutable scoped baseline policies"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_baselines"
down_revision = "0006_demo_seed"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "baselines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("capture_segment_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_baselines_version_positive")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_baselines_tenant_segment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_baselines_tenant_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_baselines_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_baselines")),
        sa.UniqueConstraint(
            "tenant_id", "device_id", "capture_segment_id", name="uq_baselines_device_segment"
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_baselines_tenant_id_id"),
    )
    op.create_index(
        "ix_baselines_tenant_segment",
        "baselines",
        ["tenant_id", "capture_segment_id", "id"],
        unique=False,
    )
    op.create_table(
        "baseline_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("baseline_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "state",
            sa.Enum(
                "active",
                "retired",
                name="baseline_state",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("approved_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("rationale", sa.String(length=500), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("peer_count", sa.Integer(), nullable=False),
        sa.Column("service_count", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "state <> 'retired' OR (peer_count = 0 AND service_count = 0)",
            name=op.f("ck_baseline_revisions_retired_empty"),
        ),
        sa.CheckConstraint(
            "effective_from >= recorded_at", name=op.f("ck_baseline_revisions_not_backdated")
        ),
        sa.CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from",
            name=op.f("ck_baseline_revisions_interval_order"),
        ),
        sa.CheckConstraint(
            "length(trim(rationale)) BETWEEN 10 AND 500",
            name=op.f("ck_baseline_revisions_rationale_length"),
        ),
        sa.CheckConstraint(
            "peer_count BETWEEN 0 AND 100 AND service_count BETWEEN 0 AND 100",
            name=op.f("ck_baseline_revisions_entry_counts"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_baseline_revisions_version_positive")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "approved_by_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_baseline_revisions_tenant_approver",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "baseline_id"],
            ["baselines.tenant_id", "baselines.id"],
            name="fk_baseline_revisions_tenant_baseline",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "owner_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_baseline_revisions_tenant_owner",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_baseline_revisions_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_baseline_revisions")),
        sa.UniqueConstraint(
            "tenant_id", "baseline_id", "version", name="uq_baseline_revisions_version"
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_baseline_revisions_tenant_id_id"),
    )
    op.create_table(
        "baseline_peers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("address", postgresql.INET(), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=True),
        sa.Column("peer_device_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "label IS NULL OR length(trim(label)) BETWEEN 1 AND 100",
            name=op.f("ck_baseline_peers_label_length"),
        ),
        sa.CheckConstraint(
            "masklen(address) = CASE family(address) WHEN 4 THEN 32 ELSE 128 END",
            name=op.f("ck_baseline_peers_host_address"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "peer_device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_baseline_peers_tenant_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "revision_id"],
            ["baseline_revisions.tenant_id", "baseline_revisions.id"],
            name="fk_baseline_peers_tenant_revision",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_baseline_peers_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_baseline_peers")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_baseline_peers_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "revision_id", "address", name="uq_baseline_peers_address"
        ),
    )
    op.create_table(
        "baseline_services",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("peer_address", postgresql.INET(), nullable=True),
        sa.Column("transport", sa.String(length=7), nullable=False),
        sa.Column("port", sa.Integer(), nullable=True),
        sa.Column("service", sa.String(length=32), nullable=True),
        sa.CheckConstraint(
            "(transport IN ('tcp','udp') AND port IS NOT NULL AND port BETWEEN 0 AND 65535) "
            "OR (transport IN ('icmp','unknown') AND port IS NULL)",
            name=op.f("ck_baseline_services_port_semantics"),
        ),
        sa.CheckConstraint(
            "service IS NULL OR service ~ '^[a-z0-9][a-z0-9_.+-]{0,31}$'",
            name=op.f("ck_baseline_services_service_format"),
        ),
        sa.CheckConstraint(
            "transport IN ('tcp','udp','icmp','unknown')",
            name=op.f("ck_baseline_services_transport_supported"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "revision_id", "peer_address"],
            ["baseline_peers.tenant_id", "baseline_peers.revision_id", "baseline_peers.address"],
            name="fk_baseline_services_same_revision_peer",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "revision_id"],
            ["baseline_revisions.tenant_id", "baseline_revisions.id"],
            name="fk_baseline_services_tenant_revision",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_baseline_services_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_baseline_services")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_baseline_services_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "revision_id",
            "peer_address",
            "transport",
            "port",
            "service",
            name="uq_baseline_services_tuple",
            postgresql_nulls_not_distinct=True,
        ),
    )


def downgrade() -> None:
    raise RuntimeError("Destructive downgrade is disabled; use reviewed recovery")
