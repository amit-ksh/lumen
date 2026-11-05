"""reviewed fixture source sessions"""

import sqlalchemy as sa
from alembic import op

revision = "0008_source_sessions"
down_revision = "0007_baselines"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_sensors_tenant_id_segment", "sensors", ["tenant_id", "id", "capture_segment_id"]
    )
    op.create_table(
        "source_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("sensor_id", sa.Uuid(), nullable=False),
        sa.Column("capture_segment_id", sa.Uuid(), nullable=False),
        sa.Column("created_credential_id", sa.Uuid(), nullable=False),
        sa.Column("fixture_id", sa.String(128), nullable=False),
        sa.Column("simulation_run_id", sa.Uuid(), nullable=True),
        sa.Column("source_type", sa.String(16), nullable=False),
        sa.Column("provenance", sa.String(32), nullable=False),
        sa.Column("manifest_sha256", sa.String(64), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("record_count", sa.Integer(), nullable=False),
        sa.Column("synthetic_start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("synthetic_end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("source_type = 'fixture'", name=op.f("ck_source_sessions_fixture_only")),
        sa.CheckConstraint(
            "provenance = 'hand_authored_synthetic'", name=op.f("ck_source_sessions_synthetic_only")
        ),
        sa.CheckConstraint(
            "fixture_id ~ '^[A-Za-z0-9_.:-]{1,128}$'",
            name=op.f("ck_source_sessions_fixture_id_format"),
        ),
        sa.CheckConstraint(
            "manifest_sha256 ~ '^[a-f0-9]{64}$' AND content_sha256 ~ '^[a-f0-9]{64}$'",
            name=op.f("ck_source_sessions_digest_format"),
        ),
        sa.CheckConstraint(
            "record_count BETWEEN 1 AND 10000", name=op.f("ck_source_sessions_record_count_bound")
        ),
        sa.CheckConstraint(
            "synthetic_end_at >= synthetic_start_at",
            name=op.f("ck_source_sessions_synthetic_interval"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_source_sessions_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "capture_segment_id"],
            ["sensors.tenant_id", "sensors.id", "sensors.capture_segment_id"],
            name="fk_source_sessions_sensor_segment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "created_credential_id"],
            [
                "sensor_credentials.tenant_id",
                "sensor_credentials.sensor_id",
                "sensor_credentials.id",
            ],
            name="fk_source_sessions_sensor_credential",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_sessions")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_source_sessions_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "sensor_id", "id", name="uq_source_sessions_tenant_sensor_id"
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "sensor_id",
            "fixture_id",
            "simulation_run_id",
            name="uq_source_sessions_replay_identity",
            postgresql_nulls_not_distinct=True,
        ),
    )


def downgrade() -> None:
    raise RuntimeError("Destructive downgrade is disabled; use reviewed recovery")
