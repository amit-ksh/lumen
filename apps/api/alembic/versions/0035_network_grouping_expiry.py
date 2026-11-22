"""Separate a completed positive-expiry group from later valid detector work."""

import sqlalchemy as sa
from alembic import op

revision = "0035_network_grouping_expiry"
down_revision = "0034_positive_evidence_expiry"
branch_labels = None
depends_on = None

ALERT = "network_alerts"
INCIDENT = "network_incidents"
CASE = "positive_evidence_expiry_cases"
EXPIRY = "evidence_expiry_id"
CASE_GROUP = "uq_positive_expiry_case_group"
INCIDENT_GROUP = "uq_incidents_expiry_group"
ALERT_SHAPE = "ck_network_alerts_expiry_group_shape"
GROUP_KEY = ["tenant_id", "device_id", "responder_ip", "responder_port", "transport"]
ALERT_KEY = [*GROUP_KEY, "rule_id", "rule_version", "bucket_at"]
INCIDENT_KEY = [*GROUP_KEY, "bucket_at"]


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(
        "LOCK TABLE network_alerts, network_incidents IN ACCESS EXCLUSIVE MODE"
    )
    op.create_unique_constraint(CASE_GROUP, CASE, ["tenant_id", "incident_id", "expiry_id"])
    op.add_column(INCIDENT, sa.Column(EXPIRY, sa.Uuid(), nullable=True))
    op.add_column(ALERT, sa.Column(EXPIRY, sa.Uuid(), nullable=True))
    op.add_column(ALERT, sa.Column("expired_incident_id", sa.Uuid(), nullable=True))
    op.create_unique_constraint(INCIDENT_GROUP, INCIDENT, ["tenant_id", "id", EXPIRY])
    op.create_foreign_key(
        "fk_incidents_expiry_case",
        INCIDENT,
        CASE,
        ["tenant_id", "id", EXPIRY],
        ["tenant_id", "incident_id", "expiry_id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f(ALERT_SHAPE), ALERT, "(evidence_expiry_id IS NULL) = (expired_incident_id IS NULL)"
    )
    op.create_foreign_key(
        "fk_alerts_expired_incident_membership",
        ALERT,
        "incident_alerts",
        ["tenant_id", "expired_incident_id", "id"],
        ["tenant_id", "incident_id", "alert_id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_alerts_expiry_group",
        ALERT,
        INCIDENT,
        ["tenant_id", "expired_incident_id", EXPIRY],
        ["tenant_id", "id", EXPIRY],
        ondelete="RESTRICT",
    )
    live = sa.text("evidence_expiry_id IS NULL")
    op.create_index("uq_alerts_active_group", ALERT, ALERT_KEY, unique=True, postgresql_where=live)
    op.create_index(
        "uq_incidents_active_group", INCIDENT, INCIDENT_KEY, unique=True, postgresql_where=live
    )
    op.drop_constraint("uq_alerts_group", ALERT, type_="unique")
    op.drop_constraint("uq_incidents_group", INCIDENT, type_="unique")


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql("LOCK TABLE audit_events, positive_evidence_expiries IN SHARE MODE")
    connection.exec_driver_sql(
        "LOCK TABLE network_alerts, network_incidents IN ACCESS EXCLUSIVE MODE"
    )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM positive_evidence_expiries) OR EXISTS ("
            "SELECT 1 FROM audit_events WHERE action = 'retention.positive_evidence_approved' "
            "OR resource_type = 'positive_evidence_expiry') "
            "OR EXISTS (SELECT 1 FROM network_alerts WHERE evidence_expiry_id IS NOT NULL) "
            "OR EXISTS (SELECT 1 FROM network_incidents WHERE evidence_expiry_id IS NOT NULL)"
        )
    ):
        raise RuntimeError("Positive evidence expiry history requires a recovery decision")
    op.create_unique_constraint("uq_alerts_group", ALERT, ALERT_KEY)
    op.create_unique_constraint("uq_incidents_group", INCIDENT, INCIDENT_KEY)
    op.drop_index("uq_alerts_active_group", table_name=ALERT)
    op.drop_index("uq_incidents_active_group", table_name=INCIDENT)
    op.drop_constraint("fk_alerts_expiry_group", ALERT, type_="foreignkey")
    op.drop_constraint("fk_alerts_expired_incident_membership", ALERT, type_="foreignkey")
    op.drop_constraint(op.f(ALERT_SHAPE), ALERT, type_="check")
    op.drop_constraint("fk_incidents_expiry_case", INCIDENT, type_="foreignkey")
    op.drop_constraint(INCIDENT_GROUP, INCIDENT, type_="unique")
    op.drop_constraint(CASE_GROUP, CASE, type_="unique")
    op.drop_column(ALERT, "expired_incident_id")
    op.drop_column(ALERT, EXPIRY)
    op.drop_column(INCIDENT, EXPIRY)
