"""Allow reviewed synthetic-PCAP source sessions beside hand-authored fixtures (ADR-0049)."""

import sqlalchemy as sa
from alembic import op

revision = "0042_pcap_sources"
down_revision = "0041_identity_retention"
branch_labels = None
depends_on = None

SESSIONS = "source_sessions"
COMPLETIONS = "source_completions"
HEX = "'^[a-f0-9]{64}$'"


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(f"LOCK TABLE {SESSIONS} IN ACCESS EXCLUSIVE MODE")
    connection.exec_driver_sql(f"LOCK TABLE {COMPLETIONS} IN ACCESS EXCLUSIVE MODE")
    op.add_column(SESSIONS, sa.Column("pcap_sha256", sa.String(64), nullable=True))
    op.add_column(SESSIONS, sa.Column("zeek_runtime_digest", sa.String(64), nullable=True))
    op.drop_constraint(op.f("ck_source_sessions_fixture_only"), SESSIONS, type_="check")
    op.drop_constraint(op.f("ck_source_sessions_synthetic_only"), SESSIONS, type_="check")
    op.create_check_constraint(
        op.f("ck_source_sessions_source_type_allowed"),
        SESSIONS,
        "source_type IN ('fixture', 'zeek')",
    )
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
    op.drop_constraint(op.f("ck_source_completions_fixture_clock"), COMPLETIONS, type_="check")
    op.create_check_constraint(
        op.f("ck_source_completions_clock_basis_allowed"),
        COMPLETIONS,
        "clock_basis IN ('registered_fixture', 'zeek_ts')",
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(f"LOCK TABLE {SESSIONS} IN ACCESS EXCLUSIVE MODE")
    connection.exec_driver_sql(f"LOCK TABLE {COMPLETIONS} IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(
        sa.text(
            f"SELECT EXISTS (SELECT 1 FROM {SESSIONS} WHERE source_type <> 'fixture') "
            f"OR EXISTS (SELECT 1 FROM {COMPLETIONS} WHERE clock_basis <> 'registered_fixture')"
        )
    ):
        raise RuntimeError("Refusing to downgrade while reviewed PCAP source rows exist")
    op.drop_constraint(op.f("ck_source_completions_clock_basis_allowed"), COMPLETIONS, "check")
    op.create_check_constraint(
        op.f("ck_source_completions_fixture_clock"),
        COMPLETIONS,
        "clock_basis = 'registered_fixture'",
    )
    op.drop_constraint(op.f("ck_source_sessions_provenance_binding"), SESSIONS, type_="check")
    op.drop_constraint(op.f("ck_source_sessions_provenance_allowed"), SESSIONS, type_="check")
    op.drop_constraint(op.f("ck_source_sessions_source_type_allowed"), SESSIONS, type_="check")
    op.create_check_constraint(
        op.f("ck_source_sessions_fixture_only"), SESSIONS, "source_type = 'fixture'"
    )
    op.create_check_constraint(
        op.f("ck_source_sessions_synthetic_only"),
        SESSIONS,
        "provenance = 'hand_authored_synthetic'",
    )
    op.drop_column(SESSIONS, "zeek_runtime_digest")
    op.drop_column(SESSIONS, "pcap_sha256")
