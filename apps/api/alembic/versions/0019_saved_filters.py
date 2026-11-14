"""Private, bounded and versioned user-owned monitoring predicates."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0019_saved_filters"
down_revision = "0018_workspace_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_filters",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("resource", sa.String(16), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("filters", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "version BETWEEN 1 AND 2147483647", name=op.f("ck_saved_filters_version_range")
        ),
        sa.CheckConstraint("schema_version = 1", name=op.f("ck_saved_filters_schema_version")),
        sa.CheckConstraint(
            "resource IN ('events', 'alerts', 'incidents')", name=op.f("ck_saved_filters_resource")
        ),
        sa.CheckConstraint(
            "length(name) BETWEEN 1 AND 64 AND name = btrim(name) AND name !~ "
            "'[[:cntrl:]]' AND name = normalize(name, NFC)",
            name=op.f("ck_saved_filters_name_format"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(filters) = 'object' AND octet_length(filters::text) <= 4096",
            name=op.f("ck_saved_filters_filters_bound"),
        ),
        sa.CheckConstraint(
            "CASE WHEN resource = 'events' THEN filters - ARRAY['device_id','sensor_id',"
            "'capture_segment_id','source_session_id','origin_ip','responder_ip',"
            "'transport','identity_status','time_quality','observed_from',"
            "'observed_until','origin_port','responder_port']::text[] = '{}'::jsonb "
            "WHEN resource = 'alerts' THEN filters - ARRAY['kind','rule_id','severity',"
            "'device_id','sensor_id','created_from','created_until']::text[] = "
            "'{}'::jsonb ELSE filters - ARRAY['kind','rule_id','severity','device_id',"
            "'sensor_id','created_from','created_until','status']::text[] = '{}'::jsonb "
            "END",
            name=op.f("ck_saved_filters_filter_keys"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_saved_filters_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "owner_id"],
            ["users.tenant_id", "users.id"],
            name="fk_saved_filters_tenant_owner",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_saved_filters")),
        sa.UniqueConstraint(
            "tenant_id", "owner_id", "resource", "name", name="uq_saved_filters_owner_resource_name"
        ),
    )


def downgrade() -> None:
    # Never silently discard a user's stored predicates during rollback.
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM saved_filters LIMIT 1)")):
        raise RuntimeError("Saved filters must be explicitly reviewed before downgrade")
    op.drop_table("saved_filters")
