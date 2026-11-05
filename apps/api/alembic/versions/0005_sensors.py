"""sensor credentials and durable heartbeat receipts"""

import sqlalchemy as sa
from alembic import op

revision = "0005_sensors"
down_revision = "0004_inventory"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sensors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("capture_segment_id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=63), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "capture_mode",
            sa.Enum(
                "fixture",
                "pcap_replay",
                "live",
                name="sensor_capture_mode",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("sensor_interface", sa.String(length=100), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "heartbeat_sequence", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.CheckConstraint("slug ~ '^[a-z][a-z0-9-]{1,62}$'", name=op.f("ck_sensors_slug_format")),
        sa.CheckConstraint(
            "(last_seen_at IS NULL AND heartbeat_sequence = 0) OR "
            "(last_seen_at IS NOT NULL AND heartbeat_sequence >= 1 AND last_seen_at >= created_at)",
            name=op.f("ck_sensors_heartbeat_consistency"),
        ),
        sa.CheckConstraint(
            "length(trim(name)) BETWEEN 1 AND 100", name=op.f("ck_sensors_name_length")
        ),
        sa.CheckConstraint(
            "sensor_interface IS NULL OR length(trim(sensor_interface)) BETWEEN 1 AND 100",
            name=op.f("ck_sensors_interface_length"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_sensors_version_positive")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_sensors_tenant_segment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_sensors_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sensors")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_sensors_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "slug", name="uq_sensors_tenant_slug"),
    )
    op.create_index(
        "ix_sensors_tenant_segment",
        "sensors",
        ["tenant_id", "capture_segment_id", "id"],
        unique=False,
    )
    op.create_table(
        "sensor_credentials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("sensor_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("key_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("revocation_reason", sa.String(length=500), nullable=True),
        sa.CheckConstraint(
            "token_hash ~ '^[a-f0-9]{64}$' AND key_id ~ '^[a-f0-9]{64}$'",
            name=op.f("ck_sensor_credentials_proof_hash_format"),
        ),
        sa.CheckConstraint(
            "(revoked_at IS NULL AND revoked_by_user_id IS NULL AND revocation_reason IS NULL) OR "
            "(revoked_at IS NOT NULL AND revoked_by_user_id IS NOT NULL "
            "AND revocation_reason IS NOT NULL "
            "AND length(trim(revocation_reason)) BETWEEN 10 AND 500 AND revoked_at >= created_at)",
            name=op.f("ck_sensor_credentials_revocation_consistency"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_sensor_credentials_tenant_creator",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "revoked_by_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_sensor_credentials_tenant_revoker",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id"],
            ["sensors.tenant_id", "sensors.id"],
            name="fk_sensor_credentials_tenant_sensor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_sensor_credentials_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sensor_credentials")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_sensor_credentials_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "sensor_id", "id", name="uq_sensor_credentials_tenant_sensor_id"
        ),
    )
    op.create_index(
        "uq_sensor_credentials_one_current",
        "sensor_credentials",
        ["tenant_id", "sensor_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_table(
        "sensor_heartbeats",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("sensor_id", sa.Uuid(), nullable=False),
        sa.Column("credential_id", sa.Uuid(), nullable=False),
        sa.Column("heartbeat_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.BigInteger(), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("previous_received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("forwarder_version", sa.String(length=32), nullable=True),
        sa.Column("zeek_version", sa.String(length=32), nullable=True),
        sa.Column(
            "reported_capture_state",
            sa.Enum(
                "unknown",
                "running",
                "stopped",
                "not_applicable",
                name="reported_capture_state",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("capture_drops", sa.BigInteger(), nullable=True),
        sa.Column("pending_records", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "request_hash ~ '^[a-f0-9]{64}$'", name=op.f("ck_sensor_heartbeats_request_hash_format")
        ),
        sa.CheckConstraint(
            "capture_drops IS NULL OR capture_drops >= 0",
            name=op.f("ck_sensor_heartbeats_drops_nonnegative"),
        ),
        sa.CheckConstraint(
            "pending_records IS NULL OR pending_records BETWEEN 0 AND 1000000",
            name=op.f("ck_sensor_heartbeats_backlog_bounds"),
        ),
        sa.CheckConstraint(
            "previous_received_at IS NULL OR previous_received_at <= received_at",
            name=op.f("ck_sensor_heartbeats_time_order"),
        ),
        sa.CheckConstraint("sequence >= 1", name=op.f("ck_sensor_heartbeats_sequence_positive")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "credential_id"],
            [
                "sensor_credentials.tenant_id",
                "sensor_credentials.sensor_id",
                "sensor_credentials.id",
            ],
            name="fk_sensor_heartbeats_same_sensor_credential",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id"],
            ["sensors.tenant_id", "sensors.id"],
            name="fk_sensor_heartbeats_tenant_sensor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_sensor_heartbeats_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sensor_heartbeats")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_sensor_heartbeats_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "sensor_id", "heartbeat_id", name="uq_sensor_heartbeats_key"
        ),
        sa.UniqueConstraint(
            "tenant_id", "sensor_id", "sequence", name="uq_sensor_heartbeats_sequence"
        ),
    )
    op.create_index(
        "ix_sensor_heartbeats_tenant_sensor_time",
        "sensor_heartbeats",
        ["tenant_id", "sensor_id", "received_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    raise RuntimeError("Destructive downgrade is disabled; use reviewed recovery")
