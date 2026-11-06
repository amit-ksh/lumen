"""human investigation workflow"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0016_investigation_workflow"
down_revision = "0015_investigation_reads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_audit_workflow_binding",
        "audit_events",
        ["tenant_id", "id", "user_actor_id", "resource_type", "resource_id", "action"],
    )
    op.create_table(
        "manual_incidents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("summary", sa.String(length=600), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("severity_max", sa.String(length=8), nullable=True),
        sa.Column("alert_count", sa.Integer(), nullable=False),
        sa.Column("assigned_user_id", sa.Uuid(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_reason", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(status='resolved' AND resolved_at IS NOT NULL AND "
            "length(trim(resolution_reason)) BETWEEN 10 AND 500 AND "
            "resolution_reason IS NOT NULL) OR (status<>'resolved' AND "
            "resolved_at IS NULL AND resolution_reason IS NULL)",
            name=op.f("ck_manual_incidents_resolution"),
        ),
        sa.CheckConstraint(
            "alert_count BETWEEN 0 AND 1000 AND ((alert_count=0 AND "
            "severity_max IS NULL) OR (alert_count>0 AND severity_max IN "
            "('low','medium') AND severity_max IS NOT NULL))",
            name=op.f("ck_manual_incidents_derived_severity"),
        ),
        sa.CheckConstraint(
            "status IN ('open','under_review','resolved') AND version BETWEEN 1 AND 2147483647",
            name=op.f("ck_manual_incidents_lifecycle"),
        ),
        sa.CheckConstraint(
            "length(trim(title)) BETWEEN 3 AND 120 AND length(trim(summary)) "
            "BETWEEN 10 AND 600 AND updated_at>=created_at",
            name=op.f("ck_manual_incidents_content_times"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assigned_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_manual_incident_assignee",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_manual_incident_tenant", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_manual_incidents")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_manual_incident_owned"),
    )
    op.create_index(
        "ix_manual_incidents_time",
        "manual_incidents",
        ["tenant_id", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "investigation_handles",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("network_id", sa.Uuid(), nullable=True),
        sa.Column("sensor_id", sa.Uuid(), nullable=True),
        sa.Column("manual_id", sa.Uuid(), nullable=True),
        sa.Column("initial_state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(kind='network' AND network_id=id AND network_id IS NOT NULL "
            "AND sensor_id IS NULL AND manual_id IS NULL) OR (kind='sensor' "
            "AND sensor_id=id AND sensor_id IS NOT NULL AND network_id IS "
            "NULL AND manual_id IS NULL) OR (kind='manual' AND manual_id=id "
            "AND manual_id IS NOT NULL AND network_id IS NULL AND sensor_id "
            "IS NULL)",
            name=op.f("ck_investigation_handles_typed_parent"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(initial_state)='object' AND octet_length(initial_state::text)<=4096",
            name=op.f("ck_investigation_handles_initial_bound"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "manual_id"],
            ["manual_incidents.tenant_id", "manual_incidents.id"],
            name="fk_handle_manual",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "network_id"],
            ["network_incidents.tenant_id", "network_incidents.id"],
            name="fk_handle_network",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id"],
            ["sensor_gap_incidents.tenant_id", "sensor_gap_incidents.id"],
            name="fk_handle_sensor",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "kind", "id", name=op.f("pk_investigation_handles")),
    )
    op.create_table(
        "investigation_receipts",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("intent_digest", sa.String(length=64), nullable=False),
        sa.Column("resulting_version", sa.Integer(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "action IN "
            "('created','attached','noted','status_changed','reopened','assigned') "
            "AND resulting_version BETWEEN 1 AND 2147483647",
            name=op.f("ck_investigation_receipts_result"),
        ),
        sa.CheckConstraint(
            "intent_digest ~ '^[a-f0-9]{64}$'", name=op.f("ck_investigation_receipts_intent_digest")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_id"],
            ["users.tenant_id", "users.id"],
            name="fk_receipt_actor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "kind", "incident_id"],
            [
                "investigation_handles.tenant_id",
                "investigation_handles.kind",
                "investigation_handles.id",
            ],
            name="fk_receipt_parent",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id", "actor_id", "operation_id", name=op.f("pk_investigation_receipts")
        ),
        sa.CheckConstraint(
            "action NOT IN ('created','attached') OR kind='manual'",
            name=op.f("ck_investigation_receipts_manual_actions"),
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "actor_id",
            "operation_id",
            "kind",
            "incident_id",
            "action",
            "resulting_version",
            name="uq_receipt_result_binding",
        ),
    )
    op.create_table(
        "investigation_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("actor_name", sa.String(length=100), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("rationale", sa.String(length=500), nullable=False),
        sa.Column("before_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after_state", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("audit_id", sa.Uuid(), nullable=False),
        sa.Column("audit_resource_type", sa.String(length=48), nullable=False),
        sa.Column("audit_action", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "action IN ('created','attached','noted','status_changed','reopened','assigned')",
            name=op.f("ck_investigation_history_action"),
        ),
        sa.CheckConstraint(
            "audit_resource_type=kind||'_incident' AND audit_action=CASE action "
            "WHEN 'created' THEN 'incident.created' WHEN 'attached' THEN 'incident.alert_linked' "
            "WHEN 'noted' THEN 'incident.note_added' "
            "WHEN 'status_changed' THEN 'incident.status_changed' "
            "WHEN 'reopened' THEN 'incident.reopened' WHEN 'assigned' THEN 'incident.assigned' END",
            name=op.f("ck_investigation_history_audit_binding"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(after_state)='object' AND "
            "octet_length(after_state::text)<=4096 AND (before_state IS NULL "
            "OR (jsonb_typeof(before_state)='object' AND "
            "octet_length(before_state::text)<=4096))",
            name=op.f("ck_investigation_history_state_bound"),
        ),
        sa.CheckConstraint(
            "length(trim(actor_name)) BETWEEN 1 AND 100 AND "
            "length(trim(rationale)) BETWEEN 10 AND 500 AND version BETWEEN "
            "1 AND 2147483647",
            name=op.f("ck_investigation_history_content"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_id", "operation_id", "kind", "incident_id", "action", "version"],
            [
                "investigation_receipts.tenant_id",
                "investigation_receipts.actor_id",
                "investigation_receipts.operation_id",
                "investigation_receipts.kind",
                "investigation_receipts.incident_id",
                "investigation_receipts.action",
                "investigation_receipts.resulting_version",
            ],
            name="fk_history_receipt",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_id"],
            ["users.tenant_id", "users.id"],
            name="fk_history_actor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            [
                "tenant_id",
                "audit_id",
                "actor_id",
                "audit_resource_type",
                "incident_id",
                "audit_action",
            ],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_history_audit",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "kind", "incident_id"],
            [
                "investigation_handles.tenant_id",
                "investigation_handles.kind",
                "investigation_handles.id",
            ],
            name="fk_history_parent",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_investigation_history")),
        sa.UniqueConstraint("tenant_id", "actor_id", "operation_id", name="uq_history_operation"),
        sa.UniqueConstraint(
            "tenant_id", "id", "kind", "incident_id", "action", name="uq_history_link_binding"
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "id",
            "kind",
            "incident_id",
            "actor_id",
            "operation_id",
            "action",
            name="uq_history_note_binding",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_history_owned"),
        sa.UniqueConstraint(
            "tenant_id", "kind", "incident_id", "version", name="uq_history_version"
        ),
    )
    op.create_index(
        "ix_history_parent_time",
        "investigation_history",
        ["tenant_id", "kind", "incident_id", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "investigation_notes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("actor_name", sa.String(length=100), nullable=False),
        sa.Column("operation_id", sa.Uuid(), nullable=False),
        sa.Column("history_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("body", sa.String(length=4000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("action='noted'", name=op.f("ck_investigation_notes_note_action")),
        sa.CheckConstraint(
            "length(trim(body)) BETWEEN 1 AND 4000 AND "
            "octet_length(body)<=16000 AND length(trim(actor_name)) BETWEEN "
            "1 AND 100",
            name=op.f("ck_investigation_notes_content"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_id"],
            ["users.tenant_id", "users.id"],
            name="fk_note_actor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            [
                "tenant_id",
                "history_id",
                "kind",
                "incident_id",
                "actor_id",
                "operation_id",
                "action",
            ],
            [
                "investigation_history.tenant_id",
                "investigation_history.id",
                "investigation_history.kind",
                "investigation_history.incident_id",
                "investigation_history.actor_id",
                "investigation_history.operation_id",
                "investigation_history.action",
            ],
            name="fk_note_history",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "kind", "incident_id"],
            [
                "investigation_handles.tenant_id",
                "investigation_handles.kind",
                "investigation_handles.id",
            ],
            name="fk_note_parent",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_id", "operation_id", "kind", "incident_id", "action", "version"],
            [
                "investigation_receipts.tenant_id",
                "investigation_receipts.actor_id",
                "investigation_receipts.operation_id",
                "investigation_receipts.kind",
                "investigation_receipts.incident_id",
                "investigation_receipts.action",
                "investigation_receipts.resulting_version",
            ],
            name="fk_note_receipt",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_investigation_notes")),
        sa.UniqueConstraint("tenant_id", "kind", "incident_id", "version", name="uq_note_version"),
        sa.UniqueConstraint("tenant_id", "actor_id", "operation_id", name="uq_note_operation"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_note_owned"),
    )
    op.create_index(
        "ix_notes_parent_version",
        "investigation_notes",
        ["tenant_id", "kind", "incident_id", "version"],
        unique=False,
    )
    op.create_table(
        "manual_incident_alerts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("network_id", sa.Uuid(), nullable=True),
        sa.Column("sensor_id", sa.Uuid(), nullable=True),
        sa.Column("history_id", sa.Uuid(), nullable=False),
        sa.Column("history_kind", sa.String(length=8), nullable=False),
        sa.Column("history_action", sa.String(length=16), nullable=False),
        sa.CheckConstraint(
            "(kind='network' AND network_id=alert_id AND network_id IS NOT "
            "NULL AND sensor_id IS NULL) OR (kind='sensor' AND "
            "sensor_id=alert_id AND sensor_id IS NOT NULL AND network_id IS "
            "NULL)",
            name=op.f("ck_manual_incident_alerts_typed_alert"),
        ),
        sa.CheckConstraint(
            "history_kind='manual' AND history_action='attached'",
            name=op.f("ck_manual_incident_alerts_history_type"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "case_id"],
            ["manual_incidents.tenant_id", "manual_incidents.id"],
            name="fk_manual_alert_case",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "history_id", "history_kind", "case_id", "history_action"],
            [
                "investigation_history.tenant_id",
                "investigation_history.id",
                "investigation_history.kind",
                "investigation_history.incident_id",
                "investigation_history.action",
            ],
            name="fk_manual_alert_history",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "network_id"],
            ["network_alerts.tenant_id", "network_alerts.id"],
            name="fk_manual_alert_network",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sensor_id"],
            ["sensor_gap_alerts.tenant_id", "sensor_gap_alerts.id"],
            name="fk_manual_alert_sensor",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_manual_incident_alerts")),
        sa.UniqueConstraint("tenant_id", "history_id", name="uq_manual_alert_history"),
        sa.UniqueConstraint("tenant_id", "case_id", "kind", "alert_id", name="uq_manual_alert"),
    )
    # Explicit registration snapshots, not fabricated past human actions.
    for table, kind, column in (
        ("network_incidents", "network", "network_id"),
        ("sensor_gap_incidents", "sensor", "sensor_id"),
    ):
        op.get_bind().execute(
            sa.text(
                f"INSERT INTO investigation_handles(tenant_id,kind,id,{column},"
                "initial_state,registered_at) "
                "SELECT tenant_id,:kind,id,id,jsonb_build_object('status',status,'version',version,"
                "'assigned_user_id',assigned_user_id,'resolved_at',resolved_at,"
                f"'resolution_reason',resolution_reason),clock_timestamp() FROM {table}"
            ),
            {"kind": kind},
        )


def downgrade() -> None:
    connection = op.get_bind()
    tables = (
        "manual_incident_alerts",
        "investigation_notes",
        "investigation_history",
        "investigation_receipts",
        "investigation_handles",
        "manual_incidents",
    )
    for table in tables:
        if connection.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {table})")):
            raise RuntimeError("Workflow data downgrade is disabled; use reviewed recovery")
    for table in tables:
        op.drop_table(table)
    op.drop_constraint("uq_audit_workflow_binding", "audit_events", type_="unique")
