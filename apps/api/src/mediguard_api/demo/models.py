from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class DemoSeedRun(Base):
    __tablename__ = "demo_seed_runs"
    __table_args__ = (
        CheckConstraint("seed_version ~ '^[a-z][a-z0-9-]{1,15}$'", name="phase_format"),
        CheckConstraint("bundle_digest ~ '^[a-f0-9]{64}$'", name="digest_format"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), primary_key=True
    )
    seed_version: Mapped[str] = mapped_column(String(16), primary_key=True)
    bundle_id: Mapped[UUID]
    bundle_digest: Mapped[str] = mapped_column(String(64))
    synthetic_epoch: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
