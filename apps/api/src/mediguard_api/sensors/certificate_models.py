from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class SensorCertificate(Base):
    """A client certificate issued to one sensor (ADR-0053).

    Tenant and sensor authority come from this row, found by the verified fingerprint, never
    from the certificate subject. Several active rows per sensor are allowed so that a
    replacement can overlap the certificate it replaces.
    """

    __tablename__ = "sensor_certificates"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_sensor_certificates_tenant_id_id"),
        UniqueConstraint("fingerprint", name="uq_sensor_certificates_fingerprint"),
        UniqueConstraint("serial", name="uq_sensor_certificates_serial"),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id"],
            ["sensors.tenant_id", "sensors.id"],
            name="fk_sensor_certificates_tenant_sensor",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "issued_by_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_sensor_certificates_tenant_issuer",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "revoked_by_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_sensor_certificates_tenant_revoker",
            ondelete="RESTRICT",
        ),
        CheckConstraint("fingerprint ~ '^[a-f0-9]{64}$'", name="fingerprint_format"),
        CheckConstraint("serial ~ '^[a-f0-9]{1,40}$'", name="serial_format"),
        CheckConstraint("not_after > not_before", name="validity_order"),
        CheckConstraint("state IN ('active','revoked')", name="state"),
        CheckConstraint(
            "(state = 'active' AND revoked_at IS NULL AND revoked_by_user_id IS NULL "
            "AND revocation_reason IS NULL) OR "
            "(state = 'revoked' AND revoked_at IS NOT NULL AND revoked_by_user_id IS NOT NULL "
            "AND revocation_reason IS NOT NULL "
            "AND length(trim(revocation_reason)) BETWEEN 10 AND 500)",
            name="revocation_consistency",
        ),
        Index("ix_sensor_certificates_sensor", "tenant_id", "sensor_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    sensor_id: Mapped[UUID]
    fingerprint: Mapped[str] = mapped_column(String(64))
    serial: Mapped[str] = mapped_column(String(40))
    key_algorithm: Mapped[str] = mapped_column(String(16))
    not_before: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    not_after: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(8), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    issued_by_user_id: Mapped[UUID]
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by_user_id: Mapped[UUID | None]
    revocation_reason: Mapped[str | None] = mapped_column(String(500))
