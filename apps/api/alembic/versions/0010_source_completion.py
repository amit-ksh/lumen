"""Immutable reviewed fixture completion and explicit event clock basis."""

import sqlalchemy as sa
from alembic import op

revision = "0010_source_completion"
down_revision = "0009_metadata_ingestion"
branch_labels = None
depends_on = None


def outcome_check(*, completed: bool) -> str:
    codes = (
        "'invalid_connection','line_too_large','duplicate_json_key','nonfinite_number',"
        "'expected_object','unreviewed_record','record_conflict'"
    )
    if completed:
        codes += ",'source_completed'"
    return (
        "(outcome IN ('accepted','duplicate') AND code = 'ok' AND event_id IS NOT NULL) "
        f"OR (outcome = 'rejected' AND code IN ({codes}) AND event_id IS NULL)"
    )


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_source_sessions_completion_facts",
        "source_sessions",
        ["tenant_id", "id", "record_count", "synthetic_start_at", "synthetic_end_at"],
    )
    op.create_table(
        "source_completions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("sensor_id", sa.Uuid(), nullable=False),
        sa.Column("source_session_id", sa.Uuid(), nullable=False),
        sa.Column("completed_credential_id", sa.Uuid(), nullable=False),
        sa.Column("completion_key", sa.Uuid(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("digest_version", sa.Integer(), nullable=False),
        sa.Column("accepted_count", sa.Integer(), nullable=False),
        sa.Column("facts_sha256", sa.String(64), nullable=False),
        sa.Column("clock_basis", sa.String(24), nullable=False),
        sa.Column("synthetic_start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("watermark_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "schema_version = 1 AND digest_version = 1", name=op.f("ck_source_completions_versions")
        ),
        sa.CheckConstraint(
            "accepted_count BETWEEN 1 AND 10000", name=op.f("ck_source_completions_count_bound")
        ),
        sa.CheckConstraint(
            "facts_sha256 ~ '^[a-f0-9]{64}$'", name=op.f("ck_source_completions_facts_digest")
        ),
        sa.CheckConstraint(
            "clock_basis = 'registered_fixture'", name=op.f("ck_source_completions_fixture_clock")
        ),
        sa.CheckConstraint(
            "watermark_at >= synthetic_start_at", name=op.f("ck_source_completions_source_interval")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_source_completions_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "source_session_id"],
            ["source_sessions.tenant_id", "source_sessions.sensor_id", "source_sessions.id"],
            name="fk_completions_source",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "completed_credential_id"],
            [
                "sensor_credentials.tenant_id",
                "sensor_credentials.sensor_id",
                "sensor_credentials.id",
            ],
            name="fk_completions_credential",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_completions")),
        sa.ForeignKeyConstraint(
            [
                "tenant_id",
                "source_session_id",
                "accepted_count",
                "synthetic_start_at",
                "watermark_at",
            ],
            [
                "source_sessions.tenant_id",
                "source_sessions.id",
                "source_sessions.record_count",
                "source_sessions.synthetic_start_at",
                "source_sessions.synthetic_end_at",
            ],
            name="fk_completions_manifest_facts",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "source_session_id", name="uq_completions_source"),
        sa.UniqueConstraint(
            "tenant_id", "id", "source_session_id", name="uq_completions_job_binding"
        ),
    )
    op.add_column(
        "network_events",
        sa.Column(
            "clock_basis", sa.String(24), nullable=False, server_default="registered_fixture"
        ),
    )
    op.alter_column("network_events", "clock_basis", server_default=None)
    op.create_check_constraint(
        op.f("ck_network_events_fixture_clock"),
        "network_events",
        "clock_basis = 'registered_fixture'",
    )
    op.add_column("evaluation_jobs", sa.Column("completion_id", sa.Uuid(), nullable=True))
    op.add_column(
        "evaluation_jobs",
        sa.Column("kind", sa.String(16), nullable=False, server_default="event_ingested"),
    )
    op.alter_column("evaluation_jobs", "kind", server_default=None)
    op.alter_column("evaluation_jobs", "event_id", existing_type=sa.Uuid(), nullable=True)
    op.create_unique_constraint(
        "uq_jobs_completion", "evaluation_jobs", ["tenant_id", "completion_id"]
    )
    op.create_foreign_key(
        "fk_jobs_source",
        "evaluation_jobs",
        "source_sessions",
        ["tenant_id", "source_session_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_jobs_completion",
        "evaluation_jobs",
        "source_completions",
        ["tenant_id", "completion_id", "source_session_id"],
        ["tenant_id", "id", "source_session_id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f("ck_evaluation_jobs_kind_binding"),
        "evaluation_jobs",
        "(kind = 'event_ingested' AND event_id IS NOT NULL AND completion_id IS NULL) OR "
        "(kind = 'source_completed' AND event_id IS NULL AND completion_id IS NOT NULL)",
    )
    op.drop_constraint(op.f("ck_ingest_results_outcome_shape"), "ingest_results", type_="check")
    op.create_check_constraint(
        op.f("ck_ingest_results_outcome_shape"), "ingest_results", outcome_check(completed=True)
    )


def downgrade() -> None:
    # Reversing an empty completion phase is supported; durable evidence is not dropped.
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM source_completions) OR "
            "EXISTS (SELECT 1 FROM ingest_results WHERE code = 'source_completed')"
        )
    ):
        raise RuntimeError("Downgrade would remove completed source evidence")
    op.drop_constraint(op.f("ck_ingest_results_outcome_shape"), "ingest_results", type_="check")
    op.create_check_constraint(
        op.f("ck_ingest_results_outcome_shape"), "ingest_results", outcome_check(completed=False)
    )
    op.drop_constraint(op.f("ck_evaluation_jobs_kind_binding"), "evaluation_jobs", type_="check")
    op.drop_constraint("fk_jobs_completion", "evaluation_jobs", type_="foreignkey")
    op.drop_constraint("fk_jobs_source", "evaluation_jobs", type_="foreignkey")
    op.drop_constraint("uq_jobs_completion", "evaluation_jobs", type_="unique")
    op.alter_column("evaluation_jobs", "event_id", existing_type=sa.Uuid(), nullable=False)
    op.drop_column("evaluation_jobs", "kind")
    op.drop_column("evaluation_jobs", "completion_id")
    op.drop_constraint(op.f("ck_network_events_fixture_clock"), "network_events", type_="check")
    op.drop_column("network_events", "clock_basis")
    op.drop_table("source_completions")
    op.drop_constraint("uq_source_sessions_completion_facts", "source_sessions", type_="unique")
