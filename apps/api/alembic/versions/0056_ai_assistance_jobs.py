"""Asynchronous cached AI assistance jobs (ADR-0063).

One tenant-scoped table: a queue and a cache in one. `request_facts` (the minimized, payload-free
evidence a worker needs) exists only while a job is pending or running and is NULL in every
terminal state; `candidate` holds the validated Candidate only, never raw model output.
Downgrade drops the table; its content is derived and expires within a day.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0056_ai_assistance_jobs"
down_revision = "0055_capture_segment_lifecycle"
branch_labels = None
depends_on = None

TABLE = "ai_assistance_jobs"
REASONS = (
    "disabled",
    "invalid_configuration",
    "timeout",
    "rate_limited",
    "unavailable",
    "invalid_output",
    "blocked",
    "too_large",
    "unsupported_claim",
    "stale_evidence",
    "superseded",
    "expired",
    "lease_lost",
)


def check(name: str, expression: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(expression, name=op.f(f"ck_{TABLE}_{name}"))


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    reasons = ",".join(f"'{item}'" for item in REASONS)
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("incident_kind", sa.String(16), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("facts_sha256", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(96), nullable=False),
        sa.Column("policy_version", sa.String(64), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(32), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("lease_token", sa.Uuid(), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_facts", postgresql.JSONB(), nullable=True),
        sa.Column("candidate", postgresql.JSONB(), nullable=True),
        sa.Column("model_version", sa.String(96), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name=f"fk_{TABLE}_tenant_id_tenants", ondelete="RESTRICT"
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "facts_sha256",
            "provider",
            "model",
            "policy_version",
            name=f"uq_{TABLE}_cache_key",
        ),
        check("state", "state IN ('pending','running','succeeded','rejected','failed')"),
        check("reason", f"reason IS NULL OR reason IN ({reasons})"),
        check("incident_kind", "incident_kind IN ('network','sensor','manual','signal')"),
        check("digest_format", "facts_sha256 ~ '^[a-f0-9]{64}$'"),
        check("attempts_bound", "attempts BETWEEN 0 AND 2"),
        check("candidate_only_when_succeeded", "(candidate IS NOT NULL) = (state = 'succeeded')"),
        check(
            "facts_cleared_when_terminal",
            "request_facts IS NULL OR state IN ('pending','running')",
        ),
        check(
            "running_has_lease",
            "state <> 'running' OR (lease_token IS NOT NULL AND lease_until IS NOT NULL)",
        ),
        check("expiry_order", "expires_at > created_at"),
    )
    op.create_index(
        f"ix_{TABLE}_tenant_state_available", TABLE, ["tenant_id", "state", "available_at"]
    )
    op.create_index(f"ix_{TABLE}_tenant_incident", TABLE, ["tenant_id", "incident_id"])


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.drop_table(TABLE)
