from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class AuditAnchor(Base):
    """Append-only record of one signed chain head written to the object-lock bucket."""

    __tablename__ = "audit_anchors"
    __table_args__ = (
        UniqueConstraint("tenant_id", "anchor_index", name="uq_audit_anchors_tenant_index"),
        UniqueConstraint("tenant_id", "object_key", name="uq_audit_anchors_tenant_object_key"),
        CheckConstraint("anchor_index >= 1", name="index_positive"),
        CheckConstraint("last_sequence >= 1", name="sequence_positive"),
        CheckConstraint("last_hash ~ '^[a-f0-9]{64}$'", name="hash_format"),
        CheckConstraint("previous_anchor_sha256 ~ '^[a-f0-9]{64}$'", name="previous_format"),
        CheckConstraint("payload_sha256 ~ '^[a-f0-9]{64}$'", name="payload_format"),
        CheckConstraint("signature_key_id ~ '^[a-f0-9]{16}$'", name="key_id_format"),
        CheckConstraint("retain_until > anchored_at", name="retention_order"),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    anchor_index: Mapped[int] = mapped_column(Integer)
    last_sequence: Mapped[int] = mapped_column(BigInteger)
    last_hash: Mapped[str] = mapped_column(String(64))
    previous_anchor_sha256: Mapped[str] = mapped_column(String(64))
    payload_sha256: Mapped[str] = mapped_column(String(64))
    object_key: Mapped[str] = mapped_column(String(200))
    object_version: Mapped[str] = mapped_column(String(200))
    retain_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    anchored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    signature_key_id: Mapped[str] = mapped_column(String(16))
