from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class LifecycleState(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"


class Tenant(Base):
    __tablename__ = "tenants"
    __table_args__ = (
        CheckConstraint("slug ~ '^[a-z][a-z0-9-]{1,62}$'", name="slug_format"),
        CheckConstraint("length(trim(display_name)) BETWEEN 1 AND 100", name="name_length"),
        CheckConstraint("lifecycle_state IN ('active','suspended')", name="lifecycle_state"),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4, server_default=text("gen_random_uuid()")
    )
    slug: Mapped[str] = mapped_column(String(63), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    lifecycle_state: Mapped[str] = mapped_column(
        String(16), default=LifecycleState.ACTIVE.value, server_default=text("'active'")
    )
    mfa_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TenantLifecycleEvent(Base):
    """Append-only (database trigger): onboarding, suspension and resume of a tenant."""

    __tablename__ = "tenant_lifecycle_events"
    __table_args__ = (
        CheckConstraint("event_type IN ('onboarded','suspended','resumed')", name="event_type"),
        CheckConstraint(
            "to_state IN ('active','suspended') AND "
            "(from_state IS NULL OR from_state IN ('active','suspended'))",
            name="states",
        ),
        CheckConstraint(
            "(event_type = 'onboarded') = (from_state IS NULL) AND "
            "(event_type <> 'suspended' OR (from_state = 'active' AND to_state = 'suspended')) AND "
            "(event_type <> 'resumed' OR (from_state = 'suspended' AND to_state = 'active')) AND "
            "(event_type <> 'onboarded' OR to_state = 'active')",
            name="transition",
        ),
        CheckConstraint("reason_code ~ '^[a-z][a-z0-9_]{0,31}$'", name="reason_code"),
        Index("ix_tenant_lifecycle_events_tenant_time", "tenant_id", "occurred_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    event_type: Mapped[str] = mapped_column(String(16))
    from_state: Mapped[str | None] = mapped_column(String(16), nullable=True)
    to_state: Mapped[str] = mapped_column(String(16))
    reason_code: Mapped[str] = mapped_column(String(32))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
