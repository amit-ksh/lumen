"""Index bounded source eligibility and cleanup without enabling deletion."""

import sqlalchemy as sa
from alembic import op

revision = "0022_retention_source_indexes"
down_revision = "0021_retention_state"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().execute(sa.text("SET LOCAL lock_timeout = '1s'"))
    op.create_index(
        "ix_batches_source_received",
        "ingest_batches",
        ["tenant_id", "source_session_id", "received_at"],
    )
    op.create_index(
        "ix_results_source",
        "ingest_results",
        ["tenant_id", "source_session_id", "batch_id", "index"],
    )
    op.create_index("ix_jobs_source", "evaluation_jobs", ["tenant_id", "source_session_id", "id"])
    op.create_index(
        "ix_failure_snapshots_source",
        "failure_window_snapshots",
        ["tenant_id", "source_session_id", "id"],
    )
    op.create_index(
        "ix_failure_witnesses_source",
        "failure_window_witnesses",
        ["tenant_id", "source_session_id", "snapshot_id", "position"],
    )


def downgrade() -> None:
    op.get_bind().execute(sa.text("SET LOCAL lock_timeout = '1s'"))
    op.drop_index("ix_failure_witnesses_source", table_name="failure_window_witnesses")
    op.drop_index("ix_failure_snapshots_source", table_name="failure_window_snapshots")
    op.drop_index("ix_jobs_source", table_name="evaluation_jobs")
    op.drop_index("ix_results_source", table_name="ingest_results")
    op.drop_index("ix_batches_source_received", table_name="ingest_batches")
