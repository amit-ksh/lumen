"""add inventory and immutable mapping revisions"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_inventory"
down_revision = "0003_browser_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "capture_segments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=63), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("capture_scope", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "slug ~ '^[a-z][a-z0-9-]{1,62}$'", name=op.f("ck_capture_segments_slug_format")
        ),
        sa.CheckConstraint(
            "length(trim(capture_scope)) BETWEEN 1 AND 500",
            name=op.f("ck_capture_segments_scope_length"),
        ),
        sa.CheckConstraint(
            "length(trim(name)) BETWEEN 1 AND 100", name=op.f("ck_capture_segments_name_length")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_capture_segments_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_capture_segments")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_capture_segments_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "slug", name="uq_capture_segments_tenant_slug"),
    )
    op.create_table(
        "devices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("asset_tag", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "profile",
            sa.Enum(
                "patient_monitor",
                "infusion_pump",
                "ventilator",
                "other",
                name="device_profile",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "description", sa.String(length=500), server_default=sa.text("''"), nullable=False
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archive_reason", sa.String(length=500), nullable=True),
        sa.CheckConstraint(
            "asset_tag ~ '^[A-Z0-9][A-Z0-9_-]{1,63}$'", name=op.f("ck_devices_asset_tag_format")
        ),
        sa.CheckConstraint(
            "(archived_at IS NULL AND archive_reason IS NULL) OR "
            "(archived_at IS NOT NULL AND archive_reason IS NOT NULL "
            "AND length(trim(archive_reason)) BETWEEN 10 AND 500)",
            name=op.f("ck_devices_archive_reason_required"),
        ),
        sa.CheckConstraint(
            "length(description) <= 500", name=op.f("ck_devices_description_length")
        ),
        sa.CheckConstraint(
            "length(trim(name)) BETWEEN 1 AND 100", name=op.f("ck_devices_name_length")
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_devices_version_positive")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_devices_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_devices")),
        sa.UniqueConstraint("tenant_id", "asset_tag", name="uq_devices_tenant_asset_tag"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_devices_tenant_id_id"),
    )
    op.create_table(
        "device_mappings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("capture_segment_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_device_mappings_version_positive")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_device_mappings_tenant_segment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_device_mappings_tenant_device",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_device_mappings_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_device_mappings")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_device_mappings_tenant_id_id"),
    )
    op.create_index(
        "ix_device_mappings_tenant_device",
        "device_mappings",
        ["tenant_id", "device_id", "id"],
        unique=False,
    )
    op.create_index(
        "ix_device_mappings_tenant_segment",
        "device_mappings",
        ["tenant_id", "capture_segment_id", "id"],
        unique=False,
    )
    op.create_table(
        "mapping_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("mapping_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("address", postgresql.INET(), nullable=False),
        sa.Column(
            "identity_confidence",
            sa.Enum(
                "high",
                "medium",
                "low",
                name="mapping_confidence",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "state",
            sa.Enum(
                "active", "retired", name="mapping_state", native_enum=False, create_constraint=True
            ),
            nullable=False,
        ),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rationale", sa.String(length=500), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "effective_from >= recorded_at", name=op.f("ck_mapping_revisions_not_backdated")
        ),
        sa.CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from",
            name=op.f("ck_mapping_revisions_interval_order"),
        ),
        sa.CheckConstraint(
            "length(trim(rationale)) BETWEEN 10 AND 500",
            name=op.f("ck_mapping_revisions_rationale_length"),
        ),
        sa.CheckConstraint(
            "masklen(address) = CASE family(address) WHEN 4 THEN 32 ELSE 128 END",
            name=op.f("ck_mapping_revisions_host_address"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_mapping_revisions_version_positive")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_mapping_revisions_tenant_actor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "mapping_id"],
            ["device_mappings.tenant_id", "device_mappings.id"],
            name="fk_mapping_revisions_tenant_mapping",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_mapping_revisions_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mapping_revisions")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_mapping_revisions_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "mapping_id", "version", name="uq_mapping_revisions_version"
        ),
    )
    op.create_index(
        "ix_mapping_revisions_tenant_mapping_time",
        "mapping_revisions",
        ["tenant_id", "mapping_id", "effective_from"],
        unique=False,
    )


def downgrade() -> None:
    raise RuntimeError("Inventory history downgrade is disabled; use reviewed recovery")
