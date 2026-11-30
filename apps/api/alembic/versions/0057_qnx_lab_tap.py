"""QNX lab-tap source kind (ADR-0065 point 4): provenance, manifest facts, two opt-ins.

Adds the `qnx_lab_tap` provenance to `source_sessions` with the sensor-asserted importer facts
(`tap_packet_count`, `tap_payload_bytes` which must be 0), and two default-false opt-ins: the
workspace switch and the per-sensor switch. Both must be on before the server accepts the kind.
"""

import sqlalchemy as sa
from alembic import op

revision = "0057_qnx_lab_tap"
down_revision = "0056_ai_assistance_jobs"
branch_labels = None
depends_on = None

SESSIONS = "source_sessions"
HEX = "'^[a-f0-9]{64}$'"


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(f"LOCK TABLE {SESSIONS} IN ACCESS EXCLUSIVE MODE")
    op.add_column(
        "workspace_settings",
        sa.Column("qnx_lab_tap_enabled", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(
        "sensors",
        sa.Column("qnx_lab_tap_opt_in", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column(SESSIONS, sa.Column("tap_packet_count", sa.Integer(), nullable=True))
    op.add_column(SESSIONS, sa.Column("tap_payload_bytes", sa.Integer(), nullable=True))
    op.drop_constraint(op.f("ck_source_sessions_provenance_binding"), SESSIONS, type_="check")
    op.drop_constraint(op.f("ck_source_sessions_provenance_allowed"), SESSIONS, type_="check")
    op.create_check_constraint(
        op.f("ck_source_sessions_provenance_allowed"),
        SESSIONS,
        "provenance IN ('hand_authored_synthetic', 'reviewed_synthetic_pcap', 'qnx_lab_tap')",
    )
    op.create_check_constraint(
        op.f("ck_source_sessions_provenance_binding"),
        SESSIONS,
        "(source_type = 'fixture' AND provenance = 'hand_authored_synthetic' "
        "AND pcap_sha256 IS NULL AND zeek_runtime_digest IS NULL "
        "AND tap_packet_count IS NULL AND tap_payload_bytes IS NULL) OR "
        "(source_type = 'zeek' AND provenance = 'reviewed_synthetic_pcap' "
        f"AND pcap_sha256 IS NOT NULL AND pcap_sha256 ~ {HEX} "
        f"AND zeek_runtime_digest IS NOT NULL AND zeek_runtime_digest ~ {HEX} "
        "AND tap_packet_count IS NULL AND tap_payload_bytes IS NULL) OR "
        "(source_type = 'zeek' AND provenance = 'qnx_lab_tap' "
        f"AND pcap_sha256 IS NOT NULL AND pcap_sha256 ~ {HEX} "
        f"AND zeek_runtime_digest IS NOT NULL AND zeek_runtime_digest ~ {HEX} "
        "AND tap_packet_count IS NOT NULL AND tap_packet_count >= 1 "
        "AND tap_payload_bytes IS NOT NULL AND tap_payload_bytes = 0)",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(f"LOCK TABLE {SESSIONS} IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(
        sa.text(f"SELECT EXISTS (SELECT 1 FROM {SESSIONS} WHERE provenance = 'qnx_lab_tap')")
    ):
        raise RuntimeError("Refusing to downgrade while QNX lab-tap source rows exist")
    op.drop_constraint(op.f("ck_source_sessions_provenance_binding"), SESSIONS, type_="check")
    op.drop_constraint(op.f("ck_source_sessions_provenance_allowed"), SESSIONS, type_="check")
    op.create_check_constraint(
        op.f("ck_source_sessions_provenance_allowed"),
        SESSIONS,
        "provenance IN ('hand_authored_synthetic', 'reviewed_synthetic_pcap')",
    )
    op.create_check_constraint(
        op.f("ck_source_sessions_provenance_binding"),
        SESSIONS,
        "(source_type = 'fixture' AND provenance = 'hand_authored_synthetic' "
        "AND pcap_sha256 IS NULL AND zeek_runtime_digest IS NULL) OR "
        "(source_type = 'zeek' AND provenance = 'reviewed_synthetic_pcap' "
        f"AND pcap_sha256 IS NOT NULL AND pcap_sha256 ~ {HEX} "
        f"AND zeek_runtime_digest IS NOT NULL AND zeek_runtime_digest ~ {HEX})",
    )
    op.drop_column(SESSIONS, "tap_payload_bytes")
    op.drop_column(SESSIONS, "tap_packet_count")
    op.drop_column("sensors", "qnx_lab_tap_opt_in")
    op.drop_column("workspace_settings", "qnx_lab_tap_enabled")
