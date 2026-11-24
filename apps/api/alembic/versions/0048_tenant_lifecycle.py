"""Tenant lifecycle state and an append-only lifecycle event log (F5; ADR-0051).

Local lab only; a commercial tenancy model and billing stay gated. Existing tenants become
active. Downgrade refuses while any lifecycle event exists or any tenant is suspended.
"""

import sqlalchemy as sa
from alembic import op

revision = "0048_tenant_lifecycle"
down_revision = "0047_external_imports"
branch_labels = None
depends_on = None

EVENTS = "tenant_lifecycle_events"
GUARD = "tenant_lifecycle_events_append_only"


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE tenants IN ACCESS EXCLUSIVE MODE")
    op.add_column(
        "tenants",
        sa.Column(
            "lifecycle_state", sa.String(16), nullable=False, server_default=sa.text("'active'")
        ),
    )
    op.create_check_constraint(
        op.f("ck_tenants_lifecycle_state"),
        "tenants",
        "lifecycle_state IN ('active','suspended')",
    )
    op.create_table(
        EVENTS,
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(16), nullable=False),
        sa.Column("from_state", sa.String(16), nullable=True),
        sa.Column("to_state", sa.String(16), nullable=False),
        sa.Column("reason_code", sa.String(32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_tenant_lifecycle_events_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "event_type IN ('onboarded','suspended','resumed')",
            name=op.f("ck_tenant_lifecycle_events_event_type"),
        ),
        sa.CheckConstraint(
            "to_state IN ('active','suspended') AND "
            "(from_state IS NULL OR from_state IN ('active','suspended'))",
            name=op.f("ck_tenant_lifecycle_events_states"),
        ),
        sa.CheckConstraint(
            "(event_type = 'onboarded') = (from_state IS NULL) AND "
            "(event_type <> 'suspended' OR (from_state = 'active' AND to_state = 'suspended')) AND "
            "(event_type <> 'resumed' OR (from_state = 'suspended' AND to_state = 'active')) AND "
            "(event_type <> 'onboarded' OR to_state = 'active')",
            name=op.f("ck_tenant_lifecycle_events_transition"),
        ),
        sa.CheckConstraint(
            "reason_code ~ '^[a-z][a-z0-9_]{0,31}$'",
            name=op.f("ck_tenant_lifecycle_events_reason_code"),
        ),
    )
    op.create_index(
        "ix_tenant_lifecycle_events_tenant_time", EVENTS, ["tenant_id", "occurred_at", "id"]
    )
    op.execute(
        sa.text(
            f"CREATE FUNCTION {GUARD}() RETURNS trigger AS $$ "
            "BEGIN RAISE EXCEPTION 'tenant_lifecycle_events is append-only'; END; "
            "$$ LANGUAGE plpgsql"
        )
    )
    op.execute(
        sa.text(
            f"CREATE TRIGGER {GUARD} BEFORE UPDATE OR DELETE ON {EVENTS} "
            f"FOR EACH ROW EXECUTE FUNCTION {GUARD}()"
        )
    )
    op.execute(
        sa.text(
            f"CREATE TRIGGER {GUARD}_truncate BEFORE TRUNCATE ON {EVENTS} "
            f"FOR EACH STATEMENT EXECUTE FUNCTION {GUARD}()"
        )
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE tenants IN ACCESS EXCLUSIVE MODE")
    connection.exec_driver_sql(f"LOCK TABLE {EVENTS} IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {EVENTS})")) or connection.scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM tenants WHERE lifecycle_state <> 'active')")
    ):
        raise RuntimeError("Tenant lifecycle history exists; downgrade refused")
    op.execute(sa.text(f"DROP TRIGGER {GUARD}_truncate ON {EVENTS}"))
    op.execute(sa.text(f"DROP TRIGGER {GUARD} ON {EVENTS}"))
    op.drop_table(EVENTS)
    op.execute(sa.text(f"DROP FUNCTION {GUARD}()"))
    op.drop_constraint(op.f("ck_tenants_lifecycle_state"), "tenants", type_="check")
    op.drop_column("tenants", "lifecycle_state")
