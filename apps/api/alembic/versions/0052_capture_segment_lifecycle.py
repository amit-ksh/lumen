"""Capture segment lifecycle (ADR-0062): edit, archive and append-only revisions.

Segments gain a description, an optimistic-concurrency version and an archive state. Every
change appends an effective-dated revision; triggers refuse UPDATE, DELETE and TRUNCATE on
that table so history cannot be rewritten. Attribution binds to segment ids, never to the
declared scope text, so an edit cannot move past events. Downgrade refuses once any revision
or archive history exists, because dropping it would erase what a segment used to say.
"""

import sqlalchemy as sa
from alembic import op

revision = "0052_capture_segment_lifecycle"
down_revision = "0051_audit_anchors"
branch_labels = None
depends_on = None

SEGMENTS = "capture_segments"
TABLE = "capture_segment_revisions"
GUARD = "capture_segment_revisions_append_only"


def check(table: str, name: str, expression: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(expression, name=op.f(f"ck_{table}_{name}"))


def upgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    op.add_column(
        SEGMENTS,
        sa.Column("description", sa.String(500), server_default=sa.text("''"), nullable=False),
    )
    op.add_column(
        SEGMENTS, sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False)
    )
    op.add_column(
        SEGMENTS,
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(SEGMENTS, sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(SEGMENTS, sa.Column("archive_reason", sa.String(500), nullable=True))
    op.execute(sa.text(f"UPDATE {SEGMENTS} SET updated_at = created_at"))
    op.create_check_constraint(
        op.f(f"ck_{SEGMENTS}_description_length"), SEGMENTS, "length(description) <= 500"
    )
    op.create_check_constraint(op.f(f"ck_{SEGMENTS}_version_positive"), SEGMENTS, "version >= 1")
    op.create_check_constraint(
        op.f(f"ck_{SEGMENTS}_archive_reason_required"),
        SEGMENTS,
        "(archived_at IS NULL AND archive_reason IS NULL) OR "
        "(archived_at IS NOT NULL AND archive_reason IS NOT NULL "
        "AND length(trim(archive_reason)) BETWEEN 10 AND 500)",
    )
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("segment_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "change",
            sa.Enum(
                "created",
                "updated",
                "archived",
                "restored",
                name="segment_change",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("capture_scope", sa.String(500), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("rationale", sa.String(500), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name=f"fk_{TABLE}_tenant_id_tenants", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "segment_id"],
            [f"{SEGMENTS}.tenant_id", f"{SEGMENTS}.id"],
            name=f"fk_{TABLE}_tenant_segment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            ["users.tenant_id", "users.id"],
            name=f"fk_{TABLE}_tenant_actor",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "segment_id", "version", name=f"uq_{TABLE}_version"),
        check(TABLE, "version_positive", "version >= 1"),
        check(TABLE, "name_length", "length(trim(name)) BETWEEN 1 AND 100"),
        check(TABLE, "scope_length", "length(trim(capture_scope)) BETWEEN 1 AND 500"),
        check(TABLE, "description_length", "length(description) <= 500"),
        check(
            TABLE,
            "rationale_length",
            "rationale IS NULL OR length(trim(rationale)) BETWEEN 10 AND 500",
        ),
    )
    op.create_index(f"ix_{TABLE}_tenant_segment", TABLE, ["tenant_id", "segment_id", "version"])
    op.execute(
        sa.text(
            f"CREATE FUNCTION {GUARD}() RETURNS trigger AS $$ "
            "BEGIN RAISE EXCEPTION 'capture_segment_revisions is append-only'; END; "
            "$$ LANGUAGE plpgsql"
        )
    )
    op.execute(
        sa.text(
            f"CREATE TRIGGER {GUARD} BEFORE UPDATE OR DELETE ON {TABLE} "
            f"FOR EACH ROW EXECUTE FUNCTION {GUARD}()"
        )
    )
    op.execute(
        sa.text(
            f"CREATE TRIGGER {GUARD}_truncate BEFORE TRUNCATE ON {TABLE} "
            f"FOR EACH STATEMENT EXECUTE FUNCTION {GUARD}()"
        )
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
    connection.exec_driver_sql(f"LOCK TABLE {SEGMENTS}, {TABLE} IN ACCESS EXCLUSIVE MODE")
    if connection.scalar(
        sa.text(
            f"SELECT EXISTS (SELECT 1 FROM {TABLE}) OR EXISTS ("
            f"SELECT 1 FROM {SEGMENTS} WHERE archived_at IS NOT NULL OR version > 1)"
        )
    ):
        raise RuntimeError("Capture segment revision or archive history exists; downgrade refused")
    op.execute(sa.text(f"DROP TRIGGER {GUARD}_truncate ON {TABLE}"))
    op.execute(sa.text(f"DROP TRIGGER {GUARD} ON {TABLE}"))
    op.drop_table(TABLE)
    op.execute(sa.text(f"DROP FUNCTION {GUARD}()"))
    for name in ("archive_reason_required", "version_positive", "description_length"):
        op.drop_constraint(op.f(f"ck_{SEGMENTS}_{name}"), SEGMENTS, type_="check")
    for column in ("archive_reason", "archived_at", "updated_at", "version", "description"):
        op.drop_column(SEGMENTS, column)
