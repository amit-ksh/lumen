"""Persist note representation without reinterpreting prior plain annotations."""

import sqlalchemy as sa
from alembic import op

revision = "0020_note_formats"
down_revision = "0019_saved_filters"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "investigation_notes",
        sa.Column("body_format", sa.String(16), server_default="plain_text", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_investigation_notes_body_format"),
        "investigation_notes",
        "body_format IN ('plain_text', 'markdown')",
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM investigation_notes "
            "WHERE body_format <> 'plain_text' LIMIT 1)"
        )
    ):
        raise RuntimeError("Markdown notes must be explicitly reviewed before downgrade")
    op.drop_constraint(
        op.f("ck_investigation_notes_body_format"), "investigation_notes", type_="check"
    )
    op.drop_column("investigation_notes", "body_format")
