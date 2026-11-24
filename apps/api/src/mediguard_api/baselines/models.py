from datetime import datetime
from enum import StrEnum
from ipaddress import IPv4Address, IPv6Address
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class BaselineState(StrEnum):
    ACTIVE = "active"
    RETIRED = "retired"


class PolicyTransport(StrEnum):
    TCP = "tcp"
    UDP = "udp"
    ICMP = "icmp"
    UNKNOWN = "unknown"


class Baseline(Base):
    __tablename__ = "baselines"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_baselines_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "id", "device_id", "capture_segment_id", name="uq_baselines_event_binding"
        ),
        UniqueConstraint(
            "tenant_id", "device_id", "capture_segment_id", name="uq_baselines_device_segment"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_baselines_tenant_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_baselines_tenant_segment",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_baselines_tenant_segment", "tenant_id", "capture_segment_id", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    device_id: Mapped[UUID]
    capture_segment_id: Mapped[UUID]
    version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BaselineRevision(Base):
    __tablename__ = "baseline_revisions"
    __mapper_args__ = {"eager_defaults": False}
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", "erasure_id", name="uq_baseline_revision_erasure"),
        ForeignKeyConstraint(
            ["tenant_id", "erasure_id", "id"],
            [
                "retention_configuration_erasures.tenant_id",
                "retention_configuration_erasures.id",
                "retention_configuration_erasures.baseline_revision_id",
            ],
            name="fk_baseline_revision_erasure",
            ondelete="RESTRICT",
            use_alter=True,
        ),
        CheckConstraint(
            "(erasure_id IS NULL AND rationale IS NOT NULL) OR "
            "(erasure_id IS NOT NULL AND rationale IS NULL AND connection_byte_limit IS NULL "
            "AND peer_count = 0 AND service_count = 0)",
            name="erasure_shape",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_baseline_revisions_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "id", "baseline_id", name="uq_baseline_revisions_parent_binding"
        ),
        UniqueConstraint(
            "tenant_id", "baseline_id", "version", name="uq_baseline_revisions_version"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "baseline_id"],
            ["baselines.tenant_id", "baselines.id"],
            name="fk_baseline_revisions_tenant_baseline",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "owner_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_baseline_revisions_tenant_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_baseline_revisions_tenant_approver",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "connection_byte_limit IS NULL OR "
            "(state = 'active' AND connection_byte_limit BETWEEN 1 AND 9223372036854775807)",
            name="connection_byte_limit",
        ),
        CheckConstraint("effective_from >= recorded_at", name="not_backdated"),
        CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from", name="interval_order"
        ),
        CheckConstraint("length(trim(rationale)) BETWEEN 10 AND 500", name="rationale_length"),
        CheckConstraint(
            "peer_count BETWEEN 0 AND 100 AND service_count BETWEEN 0 AND 100", name="entry_counts"
        ),
        CheckConstraint(
            "state <> 'retired' OR (peer_count = 0 AND service_count = 0)", name="retired_empty"
        ),
        # Approved DNS domain suffixes (ADR-0047) live beside, not inside, the original checks.
        CheckConstraint("domain_count BETWEEN 0 AND 100", name="domain_count_bound"),
        CheckConstraint("state <> 'retired' OR domain_count = 0", name="domain_retired_empty"),
        CheckConstraint("erasure_id IS NULL OR domain_count = 0", name="domain_erasure_shape"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    baseline_id: Mapped[UUID]
    version: Mapped[int] = mapped_column(Integer)
    state: Mapped[BaselineState] = mapped_column(
        Enum(
            BaselineState,
            native_enum=False,
            create_constraint=True,
            values_callable=lambda cls: [item.value for item in cls],
            name="baseline_state",
        )
    )
    owner_user_id: Mapped[UUID]
    approved_by_user_id: Mapped[UUID]
    rationale: Mapped[str | None] = mapped_column(String(500))
    erasure_id: Mapped[UUID | None]
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    peer_count: Mapped[int] = mapped_column(Integer)
    service_count: Mapped[int] = mapped_column(Integer)
    domain_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    connection_byte_limit: Mapped[int | None] = mapped_column(BigInteger)


class BaselinePeer(Base):
    __tablename__ = "baseline_peers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_baseline_peers_tenant_id_id"),
        UniqueConstraint("tenant_id", "revision_id", "address", name="uq_baseline_peers_address"),
        ForeignKeyConstraint(
            ["tenant_id", "revision_id"],
            ["baseline_revisions.tenant_id", "baseline_revisions.id"],
            name="fk_baseline_peers_tenant_revision",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "peer_device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_baseline_peers_tenant_device",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "masklen(address) = CASE family(address) WHEN 4 THEN 32 ELSE 128 END",
            name="host_address",
        ),
        CheckConstraint(
            "label IS NULL OR length(trim(label)) BETWEEN 1 AND 100", name="label_length"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    revision_id: Mapped[UUID]
    address: Mapped[IPv4Address | IPv6Address] = mapped_column(INET)
    label: Mapped[str | None] = mapped_column(String(100))
    peer_device_id: Mapped[UUID | None]


class BaselineService(Base):
    __tablename__ = "baseline_services"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_baseline_services_tenant_id_id"),
        UniqueConstraint(
            "tenant_id",
            "revision_id",
            "peer_address",
            "transport",
            "port",
            "service",
            name="uq_baseline_services_tuple",
            postgresql_nulls_not_distinct=True,
        ),
        ForeignKeyConstraint(
            ["tenant_id", "revision_id"],
            ["baseline_revisions.tenant_id", "baseline_revisions.id"],
            name="fk_baseline_services_tenant_revision",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "revision_id", "peer_address"],
            ["baseline_peers.tenant_id", "baseline_peers.revision_id", "baseline_peers.address"],
            name="fk_baseline_services_same_revision_peer",
            ondelete="RESTRICT",
        ),
        CheckConstraint("transport IN ('tcp','udp','icmp','unknown')", name="transport_supported"),
        CheckConstraint(
            "(transport IN ('tcp','udp') AND port IS NOT NULL AND port BETWEEN 0 AND 65535) "
            "OR (transport IN ('icmp','unknown') AND port IS NULL)",
            name="port_semantics",
        ),
        CheckConstraint(
            "service IS NULL OR service ~ '^[a-z0-9][a-z0-9_.+-]{0,31}$'", name="service_format"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    revision_id: Mapped[UUID]
    peer_address: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
    transport: Mapped[str] = mapped_column(String(7))
    port: Mapped[int | None] = mapped_column(Integer)
    service: Mapped[str | None] = mapped_column(String(32))


class BaselineDomain(Base):
    """Approved DNS suffix (normalized, reserved-label only) in one immutable revision."""

    __tablename__ = "baseline_domains"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_baseline_domains_tenant_id_id"),
        UniqueConstraint("tenant_id", "revision_id", "suffix", name="uq_baseline_domains_suffix"),
        ForeignKeyConstraint(
            ["tenant_id", "revision_id"],
            ["baseline_revisions.tenant_id", "baseline_revisions.id"],
            name="fk_baseline_domains_tenant_revision",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "length(suffix) BETWEEN 1 AND 253 AND suffix = lower(suffix) "
            "AND suffix ~ '^[a-z0-9_.-]+$' AND suffix !~ '[.][.]' "
            "AND (suffix ~ '(^|[.])(test|example|invalid)$' "
            "OR suffix ~ '(^|[.])(in-addr|ip6)[.]arpa$')",
            name="reserved_suffix",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    revision_id: Mapped[UUID]
    suffix: Mapped[str] = mapped_column(String(253))
