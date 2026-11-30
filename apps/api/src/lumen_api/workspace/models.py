from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from lumen_api.db import Base


class WorkspaceSettings(Base):
    __tablename__ = "workspace_settings"
    __mapper_args__ = {"eager_defaults": False}
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "updated_by"],
            ["users.tenant_id", "users.id"],
            name="fk_workspace_settings_tenant_updater",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version BETWEEN 1 AND 2147483647", name="version_range"),
        CheckConstraint(
            "length(display_label) BETWEEN 1 AND 100 AND display_label = btrim(display_label) "
            "AND display_label !~ '[[:cntrl:]]'",
            name="label_format",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), primary_key=True
    )
    version: Mapped[int] = mapped_column(Integer)
    display_label: Mapped[str] = mapped_column(String(100))
    updated_by: Mapped[UUID] = mapped_column()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Synthetic DNS enrichment (ADR-0047): closed boolean, off unless an administrator opts in.
    dns_enrichment_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    # Synthetic passive DHCP/ARP identity (ADR-0048): off unless an administrator opts in.
    passive_identity_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    # QNX lab tap (ADR-0065 point 4): off unless the lab seed enables it; sensor opt-in too.
    qnx_lab_tap_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
