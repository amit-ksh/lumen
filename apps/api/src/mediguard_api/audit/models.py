from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class AuditHead(Base):
    __tablename__ = "audit_heads"
    __table_args__ = (
        CheckConstraint("last_sequence >= 0", name="sequence_nonnegative"),
        CheckConstraint("last_hash ~ '^[a-f0-9]{64}$'", name="hash_format"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), primary_key=True
    )
    last_sequence: Mapped[int] = mapped_column(BigInteger, default=0, server_default=text("0"))
    last_hash: Mapped[str] = mapped_column(
        String(64), default="0" * 64, server_default=text("repeat('0',64)")
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_owned_resource", "tenant_id", "resource_id"),
        UniqueConstraint("tenant_id", "id", name="uq_audit_events_tenant_id_id"),
        UniqueConstraint("tenant_id", "sequence", name="uq_audit_events_tenant_sequence"),
        UniqueConstraint(
            "tenant_id",
            "id",
            "user_actor_id",
            "resource_type",
            "resource_id",
            "action",
            name="uq_audit_workflow_binding",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "user_actor_id"],
            ["users.tenant_id", "users.id"],
            name="fk_audit_events_tenant_user",
            ondelete="RESTRICT",
        ),
        CheckConstraint("sequence >= 1", name="sequence_positive"),
        CheckConstraint("encoding_version = 1", name="encoding_version"),
        CheckConstraint(
            "previous_hash ~ '^[a-f0-9]{64}$' AND entry_hash ~ '^[a-f0-9]{64}$'", name="hash_format"
        ),
        CheckConstraint(
            "(actor_type = 'user' AND user_actor_id IS NOT NULL) OR "
            "(actor_type = 'system' AND user_actor_id IS NULL)",
            name="actor_consistency",
        ),
        CheckConstraint("action ~ '^[a-z][a-z0-9_.]{0,63}$'", name="action_format"),
        CheckConstraint("resource_type ~ '^[a-z][a-z0-9_]{0,47}$'", name="resource_type_format"),
        CheckConstraint(
            "jsonb_typeof(metadata) = 'object' AND octet_length(metadata::text) <= 2048",
            name="metadata_bound",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), index=True
    )
    sequence: Mapped[int] = mapped_column(BigInteger)
    encoding_version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    actor_type: Mapped[str] = mapped_column(String(8))
    user_actor_id: Mapped[UUID | None] = mapped_column(nullable=True)
    action: Mapped[str] = mapped_column(String(64))
    resource_type: Mapped[str] = mapped_column(String(48))
    resource_id: Mapped[UUID] = mapped_column()
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    request_id: Mapped[UUID] = mapped_column()
    details: Mapped[dict[str, object]] = mapped_column("metadata", JSONB)
    previous_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64))
