"""Register exact per-connection volume detection without rewriting old rules."""

import hashlib
import json

import sqlalchemy as sa
from alembic import op

revision = "0032_connection_volume_rule"
down_revision = "0031_baseline_connection_limit"
branch_labels = None
depends_on = None

SPEC = {
    "rule_id": "NET-004",
    "version": 1,
    "predicate": "origin_plus_response_bytes_exceed_original_approved_limit",
    "identity": "unambiguous_high_static",
    "active_baseline_required": True,
    "counters": "both_recorded_required",
    "comparison": "exact_integer_strictly_greater",
    "limit": "original_baseline_revision",
    "severity": "medium",
    "confidence": "high",
    "grouping_seconds": 300,
}
BASE_REASON = (
    "reason IN ('identity_unresolved','identity_not_high',"
    "'baseline_not_active','within_baseline','peer_not_approved',"
    "'port_transport_not_approved','failure_threshold',"
    "'below_failure_threshold','not_failure','not_tcp','late_excluded',"
    "'skew_excluded')"
)
BASE_DECISION = (
    "(outcome = 'matched' AND device_id IS NOT NULL AND reason IN "
    "('peer_not_approved','port_transport_not_approved','failure_threshold')) "
    "OR (outcome = 'not_matched' AND reason IN ('within_baseline',"
    "'below_failure_threshold')) OR (outcome = 'not_applicable' AND reason IN "
    "('identity_unresolved','identity_not_high','baseline_not_active',"
    "'not_failure','not_tcp','late_excluded','skew_excluded'))"
)
VOLUME_REASON = (
    "reason IN ('identity_unresolved','identity_not_high',"
    "'baseline_not_active','within_baseline','peer_not_approved',"
    "'port_transport_not_approved','failure_threshold',"
    "'below_failure_threshold','not_failure','not_tcp','late_excluded',"
    "'skew_excluded','connection_byte_limit_exceeded',"
    "'within_connection_byte_limit','connection_counters_unavailable',"
    "'volume_not_configured')"
)
VOLUME_DECISION = (
    "(rule_id <> 'NET-004' AND ((outcome = 'matched' AND device_id IS NOT NULL "
    "AND reason IN ('peer_not_approved','port_transport_not_approved',"
    "'failure_threshold')) OR (outcome = 'not_matched' AND reason IN "
    "('within_baseline','below_failure_threshold')) OR (outcome = "
    "'not_applicable' AND reason IN ('identity_unresolved','identity_not_high',"
    "'baseline_not_active','not_failure','not_tcp','late_excluded',"
    "'skew_excluded')))) OR (rule_id = 'NET-004' AND ((outcome = 'matched' AND "
    "device_id IS NOT NULL AND reason = 'connection_byte_limit_exceeded') OR "
    "(outcome = 'not_matched' AND reason = 'within_connection_byte_limit') OR "
    "(outcome = 'not_applicable' AND reason IN ('identity_unresolved',"
    "'identity_not_high','baseline_not_active',"
    "'connection_counters_unavailable','volume_not_configured'))))"
)

NETWORK_TABLES = ("rule_tasks", "rule_evaluations", "network_alerts")


def checks(*, volume: bool) -> None:
    rules = "'NET-001','NET-002','NET-003'" + (",'NET-004'" if volume else "")
    op.drop_constraint(op.f("ck_rule_definitions_known_version"), "rule_definitions", type_="check")
    op.create_check_constraint(
        op.f("ck_rule_definitions_known_version"),
        "rule_definitions",
        f"rule_id IN ({rules},'SYS-001') AND version = 1",
    )
    for table in NETWORK_TABLES:
        name = op.f(f"ck_{table}_network_rule")
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"rule_id IN ({rules})")
    for name, sql in (
        ("reason", VOLUME_REASON if volume else BASE_REASON),
        ("decision_shape", VOLUME_DECISION if volume else BASE_DECISION),
    ):
        constraint = op.f(f"ck_rule_evaluations_{name}")
        op.drop_constraint(constraint, "rule_evaluations", type_="check")
        op.create_check_constraint(constraint, "rule_evaluations", sql)


def upgrade() -> None:
    op.get_bind().exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    checks(volume=True)
    encoded = json.dumps(SPEC, sort_keys=True, separators=(",", ":"))
    op.bulk_insert(
        sa.table(
            "rule_definitions",
            sa.column("rule_id", sa.String),
            sa.column("version", sa.Integer),
            sa.column("spec_json", sa.String),
            sa.column("spec_sha256", sa.String),
        ),
        [
            {
                "rule_id": SPEC["rule_id"],
                "version": SPEC["version"],
                "spec_json": encoded,
                "spec_sha256": hashlib.sha256(encoded.encode()).hexdigest(),
            }
        ],
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(
        "LOCK TABLE rule_definitions, rule_tasks, rule_evaluations, network_alerts "
        "IN ACCESS EXCLUSIVE MODE"
    )
    if any(
        connection.scalar(
            sa.text(f"SELECT EXISTS (SELECT 1 FROM {table} WHERE rule_id = 'NET-004')")
        )
        for table in NETWORK_TABLES
    ):
        raise RuntimeError("Recorded volume detection requires an explicit recovery decision")
    connection.execute(sa.text("DELETE FROM rule_definitions WHERE rule_id = 'NET-004'"))
    checks(volume=False)
