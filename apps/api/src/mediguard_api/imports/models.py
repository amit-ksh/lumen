"""Synthetic external imports: batches, effective-dated attributes and binding suggestions (F11).

Local lab only; the external gate is open. A batch is one validated file. Attributes are
descriptive facts (CMMS model and location label, NAC posture label, LLDP neighbor) with a source
and a confidence; they never change identity resolution. A NAC row can only produce a pending
suggestion, and a suggestion has no effect on the resolver until an administrator approves it
through the ordinary binding path.
"""

from datetime import datetime
from ipaddress import IPv4Address, IPv6Address
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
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
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base

KINDS = "('cmms_assets','nac_endpoints','lldp_neighbors')"


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_import_batches_tenant_id_id"),
        UniqueConstraint("tenant_id", "kind", "digest", name="uq_import_batches_digest"),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_import_batches_creator",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "applied_by"],
            ["users.tenant_id", "users.id"],
            name="fk_import_batches_applier",
            ondelete="RESTRICT",
        ),
        CheckConstraint(f"kind IN {KINDS}", name="kind"),
        CheckConstraint("contract_version = 1", name="version"),
        CheckConstraint("digest ~ '^[a-f0-9]{64}$'", name="digest"),
        CheckConstraint("status IN ('previewed','applied')", name="status"),
        CheckConstraint("row_count BETWEEN 1 AND 500", name="row_count"),
        CheckConstraint(
            "jsonb_typeof(content_rows) = 'array' AND pg_column_size(content_rows) <= 262144",
            name="rows_bound",
        ),
        CheckConstraint(
            "jsonb_typeof(diff) = 'object' AND pg_column_size(diff) <= 262144", name="diff_bound"
        ),
        CheckConstraint(
            "(status = 'previewed' AND applied_by IS NULL AND applied_at IS NULL) OR "
            "(status = 'applied' AND applied_by IS NOT NULL AND applied_at IS NOT NULL)",
            name="applied_shape",
        ),
        Index("ix_import_batches_tenant_created", "tenant_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(16))
    contract_version: Mapped[int] = mapped_column(Integer)
    digest: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(9))
    row_count: Mapped[int] = mapped_column(Integer)
    content_rows: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    diff: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_by: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    applied_by: Mapped[UUID | None]
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExternalAssetAttribute(Base):
    """One effective-dated descriptive attribute of a device, with its source and confidence."""

    __tablename__ = "external_asset_attributes"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_external_asset_attributes_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_external_asset_attributes_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "batch_id"],
            ["import_batches.tenant_id", "import_batches.id"],
            name="fk_external_asset_attributes_batch",
            ondelete="RESTRICT",
        ),
        CheckConstraint("source_kind IN ('cmms','nac','lldp')", name="source_kind"),
        CheckConstraint(
            "(source_kind = 'cmms' AND attribute IN ('model','location_label') AND qualifier = '') "
            "OR (source_kind = 'nac' AND attribute = 'nac_posture' AND qualifier = '') "
            "OR (source_kind = 'lldp' AND attribute = 'lldp_neighbor' "
            "AND length(qualifier) BETWEEN 1 AND 32)",
            name="attribute_shape",
        ),
        CheckConstraint("confidence IN ('low','medium','high')", name="confidence"),
        CheckConstraint("length(value) BETWEEN 1 AND 64", name="value_length"),
        CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from", name="interval_order"
        ),
        Index(
            "uq_external_asset_attributes_current",
            "tenant_id",
            "device_id",
            "attribute",
            "qualifier",
            unique=True,
            postgresql_where=text("effective_until IS NULL"),
        ),
        Index("ix_external_asset_attributes_device", "tenant_id", "device_id", "effective_from"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    device_id: Mapped[UUID]
    batch_id: Mapped[UUID]
    source_kind: Mapped[str] = mapped_column(String(4))
    attribute: Mapped[str] = mapped_column(String(16))
    qualifier: Mapped[str] = mapped_column(String(32), default="", server_default=text("''"))
    value: Mapped[str] = mapped_column(String(64))
    confidence: Mapped[str] = mapped_column(String(6))
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BindingSuggestion(Base):
    """A NAC-derived proposal to bind a synthetic MAC; inert until an administrator approves."""

    __tablename__ = "binding_suggestions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_binding_suggestions_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "batch_id"],
            ["import_batches.tenant_id", "import_batches.id"],
            name="fk_binding_suggestions_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_binding_suggestions_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_binding_suggestions_segment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "binding_id"],
            ["device_hardware_bindings.tenant_id", "device_hardware_bindings.id"],
            name="fk_binding_suggestions_binding",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "decided_by"],
            ["users.tenant_id", "users.id"],
            name="fk_binding_suggestions_decider",
            ondelete="RESTRICT",
        ),
        CheckConstraint("mac ~ '^02(:[0-9a-f]{2}){5}$'", name="synthetic_mac"),
        CheckConstraint("status IN ('pending','approved','rejected')", name="status"),
        CheckConstraint(
            "(status = 'pending' AND binding_id IS NULL AND decided_by IS NULL "
            "AND decided_at IS NULL AND decision_rationale IS NULL) OR "
            "(status = 'approved' AND binding_id IS NOT NULL AND decided_by IS NOT NULL "
            "AND decided_at IS NOT NULL AND length(trim(decision_rationale)) BETWEEN 10 AND 500) "
            "OR (status = 'rejected' AND binding_id IS NULL AND decided_by IS NOT NULL "
            "AND decided_at IS NOT NULL AND length(trim(decision_rationale)) BETWEEN 10 AND 500)",
            name="decision_shape",
        ),
        Index(
            "uq_binding_suggestions_pending",
            "tenant_id",
            "capture_segment_id",
            "mac",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_binding_suggestions_tenant_status", "tenant_id", "status", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    batch_id: Mapped[UUID]
    device_id: Mapped[UUID]
    capture_segment_id: Mapped[UUID]
    mac: Mapped[str] = mapped_column(String(17))
    ip: Mapped[IPv4Address | IPv6Address] = mapped_column(INET)
    status: Mapped[str] = mapped_column(String(8))
    binding_id: Mapped[UUID | None]
    decided_by: Mapped[UUID | None]
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_rationale: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
