from datetime import datetime
from enum import StrEnum
from ipaddress import IPv4Address, IPv6Address
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class DeviceProfile(StrEnum):
    PATIENT_MONITOR = "patient_monitor"
    INFUSION_PUMP = "infusion_pump"
    VENTILATOR = "ventilator"
    OTHER = "other"


class IdentityConfidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class MappingState(StrEnum):
    ACTIVE = "active"
    RETIRED = "retired"


class CaptureSegment(Base):
    __tablename__ = "capture_segments"
    # No RETURNING of the lifecycle columns: an INSERT must also work on a pre-0052 schema.
    __mapper_args__ = {"eager_defaults": False}
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_capture_segments_tenant_id_id"),
        UniqueConstraint("tenant_id", "slug", name="uq_capture_segments_tenant_slug"),
        CheckConstraint("slug ~ '^[a-z][a-z0-9-]{1,62}$'", name="slug_format"),
        CheckConstraint("length(trim(name)) BETWEEN 1 AND 100", name="name_length"),
        CheckConstraint("length(trim(capture_scope)) BETWEEN 1 AND 500", name="scope_length"),
        CheckConstraint("length(description) <= 500", name="description_length"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "(archived_at IS NULL AND archive_reason IS NULL) OR "
            "(archived_at IS NOT NULL AND archive_reason IS NOT NULL "
            "AND length(trim(archive_reason)) BETWEEN 10 AND 500)",
            name="archive_reason_required",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    slug: Mapped[str] = mapped_column(String(63))
    name: Mapped[str] = mapped_column(String(100))
    capture_scope: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Lifecycle columns are server-defaulted so an INSERT from an older ORM shape stays valid.
    description: Mapped[str] = mapped_column(String(500), server_default=text("''"))
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=text("NULL")
    )
    archive_reason: Mapped[str | None] = mapped_column(String(500), server_default=text("NULL"))


class SegmentChange(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    ARCHIVED = "archived"
    RESTORED = "restored"


class CaptureSegmentRevision(Base):
    """Append-only, effective-dated record of a segment's declared fields and lifecycle."""

    __tablename__ = "capture_segment_revisions"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "segment_id", "version", name="uq_capture_segment_revisions_version"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_capture_segment_revisions_tenant_segment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_capture_segment_revisions_tenant_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("length(trim(name)) BETWEEN 1 AND 100", name="name_length"),
        CheckConstraint("length(trim(capture_scope)) BETWEEN 1 AND 500", name="scope_length"),
        CheckConstraint("length(description) <= 500", name="description_length"),
        CheckConstraint(
            "rationale IS NULL OR length(trim(rationale)) BETWEEN 10 AND 500",
            name="rationale_length",
        ),
        Index("ix_capture_segment_revisions_tenant_segment", "tenant_id", "segment_id", "version"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    segment_id: Mapped[UUID]
    version: Mapped[int] = mapped_column(Integer)
    change: Mapped[SegmentChange] = mapped_column(
        Enum(
            SegmentChange,
            native_enum=False,
            create_constraint=True,
            values_callable=lambda cls: [item.value for item in cls],
            name="segment_change",
        )
    )
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500))
    capture_scope: Mapped[str] = mapped_column(String(500))
    archived: Mapped[bool]
    rationale: Mapped[str | None] = mapped_column(String(500))
    # Null for the creation snapshot written before lifecycle history existed.
    actor_user_id: Mapped[UUID | None]
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_devices_tenant_id_id"),
        UniqueConstraint("tenant_id", "asset_tag", name="uq_devices_tenant_asset_tag"),
        CheckConstraint("asset_tag ~ '^[A-Z0-9][A-Z0-9_-]{1,63}$'", name="asset_tag_format"),
        CheckConstraint("length(trim(name)) BETWEEN 1 AND 100", name="name_length"),
        CheckConstraint("length(description) <= 500", name="description_length"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "(erasure_id IS NULL AND asset_tag IS NOT NULL AND name IS NOT NULL "
            "AND profile IS NOT NULL AND description IS NOT NULL AND "
            "((archived_at IS NULL AND archive_reason IS NULL) OR "
            "(archived_at IS NOT NULL AND archive_reason IS NOT NULL "
            "AND length(trim(archive_reason)) BETWEEN 10 AND 500))) OR "
            "(erasure_id IS NOT NULL AND archived_at IS NOT NULL AND asset_tag IS NULL "
            "AND name IS NULL AND profile IS NULL AND description IS NULL "
            "AND archive_reason IS NULL)",
            name="erasure_shape",
        ),
        UniqueConstraint("tenant_id", "id", "erasure_id", name="uq_device_erasure_marker"),
        ForeignKeyConstraint(
            ["tenant_id", "erasure_id", "id"],
            [
                "retention_device_erasures.tenant_id",
                "retention_device_erasures.id",
                "retention_device_erasures.device_id",
            ],
            name="fk_devices_erasure_receipt",
            use_alter=True,
            ondelete="RESTRICT",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    asset_tag: Mapped[str | None] = mapped_column(String(64))
    name: Mapped[str | None] = mapped_column(String(100))
    profile: Mapped[DeviceProfile | None] = mapped_column(
        Enum(
            DeviceProfile,
            native_enum=False,
            create_constraint=True,
            values_callable=lambda cls: [item.value for item in cls],
            name="device_profile",
        )
    )
    description: Mapped[str | None] = mapped_column(
        String(500), default="", server_default=text("''")
    )
    version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archive_reason: Mapped[str | None] = mapped_column(String(500))
    erasure_id: Mapped[UUID | None]


class DeviceMapping(Base):
    __tablename__ = "device_mappings"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_device_mappings_tenant_id_id"),
        UniqueConstraint(
            "tenant_id",
            "id",
            "device_id",
            "capture_segment_id",
            name="uq_device_mappings_event_binding",
        ),
        UniqueConstraint(
            "tenant_id", "id", "capture_segment_id", name="uq_device_mappings_candidate_binding"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_device_mappings_tenant_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_device_mappings_tenant_segment",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_device_mappings_tenant_device", "tenant_id", "device_id", "id"),
        Index("ix_device_mappings_tenant_segment", "tenant_id", "capture_segment_id", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    device_id: Mapped[UUID]
    capture_segment_id: Mapped[UUID]
    version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MappingRevision(Base):
    __tablename__ = "mapping_revisions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", "erasure_id", name="uq_mapping_revision_erasure"),
        ForeignKeyConstraint(
            ["tenant_id", "erasure_id", "id"],
            [
                "retention_configuration_erasures.tenant_id",
                "retention_configuration_erasures.id",
                "retention_configuration_erasures.mapping_revision_id",
            ],
            name="fk_mapping_revision_erasure",
            ondelete="RESTRICT",
            use_alter=True,
        ),
        CheckConstraint(
            "(erasure_id IS NULL AND address IS NOT NULL AND identity_confidence IS NOT NULL "
            "AND rationale IS NOT NULL) OR (erasure_id IS NOT NULL AND address IS NULL "
            "AND identity_confidence IS NULL AND rationale IS NULL)",
            name="erasure_shape",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_mapping_revisions_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "id", "mapping_id", name="uq_mapping_revisions_parent_binding"
        ),
        UniqueConstraint("tenant_id", "mapping_id", "version", name="uq_mapping_revisions_version"),
        ForeignKeyConstraint(
            ["tenant_id", "mapping_id"],
            ["device_mappings.tenant_id", "device_mappings.id"],
            name="fk_mapping_revisions_tenant_mapping",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_mapping_revisions_tenant_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from", name="interval_order"
        ),
        CheckConstraint("effective_from >= recorded_at", name="not_backdated"),
        CheckConstraint("length(trim(rationale)) BETWEEN 10 AND 500", name="rationale_length"),
        CheckConstraint(
            "masklen(address) = CASE family(address) WHEN 4 THEN 32 ELSE 128 END",
            name="host_address",
        ),
        Index(
            "ix_mapping_revisions_tenant_mapping_time", "tenant_id", "mapping_id", "effective_from"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    mapping_id: Mapped[UUID]
    version: Mapped[int] = mapped_column(Integer)
    address: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
    identity_confidence: Mapped[IdentityConfidence | None] = mapped_column(
        Enum(
            IdentityConfidence,
            native_enum=False,
            create_constraint=True,
            values_callable=lambda cls: [item.value for item in cls],
            name="mapping_confidence",
        )
    )
    state: Mapped[MappingState] = mapped_column(
        Enum(
            MappingState,
            native_enum=False,
            create_constraint=True,
            values_callable=lambda cls: [item.value for item in cls],
            name="mapping_state",
        )
    )
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rationale: Mapped[str | None] = mapped_column(String(500))
    erasure_id: Mapped[UUID | None]
    actor_user_id: Mapped[UUID]
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
