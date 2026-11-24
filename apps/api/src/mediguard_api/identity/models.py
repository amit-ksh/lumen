"""Synthetic passive identity: observations, hardware bindings and ID rule evaluations (ADR-0048).

Observations hold allowlisted DHCP/ARP facts only (no hostname, client id, vendor class, FQDN or
payload). Bindings are administrator-approved and effective-dated with append-only revisions.
Evaluations are the typed, immutable decision rows that signal alert evidence points at.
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
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base

MAC_PATTERN = "mac ~ '^02(:[0-9a-f]{2}){5}$'"
ID_001_REASONS = (
    "mac_not_bound",
    "static_mapping_overrides",
    "no_prior_observation",
    "same_address_as_prior",
    "bound_mac_new_address",
)
ID_002_REASONS = ("single_mac_claim", "address_claimed_by_multiple_macs")
EVALUATION_SHAPE = (
    "(rule_id = 'ID-001' AND subject_kind = 'device' AND ("
    "(eval_outcome = 'matched' AND eval_reason = 'bound_mac_new_address' "
    "AND device_id IS NOT NULL AND witness IS NOT NULL) OR "
    "(eval_outcome = 'not_matched' AND eval_reason = 'same_address_as_prior' "
    "AND device_id IS NOT NULL AND witness IS NULL) OR "
    "(eval_outcome = 'not_applicable' AND eval_reason IN "
    "('mac_not_bound','static_mapping_overrides','no_prior_observation') AND witness IS NULL))) "
    "OR (rule_id = 'ID-002' AND subject_kind = 'segment_address' AND device_id IS NULL AND ("
    "(eval_outcome = 'matched' AND eval_reason = 'address_claimed_by_multiple_macs' "
    "AND witness IS NOT NULL) OR "
    "(eval_outcome = 'not_matched' AND eval_reason = 'single_mac_claim' AND witness IS NULL)))"
)


class IdentityObservation(Base):
    """One allowlisted DHCP lease or ARP observation from a reviewed synthetic fixture."""

    __tablename__ = "passive_identity_observations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_passive_identity_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "id", "capture_segment_id", name="uq_passive_identity_segment_binding"
        ),
        UniqueConstraint(
            "tenant_id", "sensor_id", "fingerprint", name="uq_passive_identity_fingerprint"
        ),
        UniqueConstraint(
            "tenant_id", "sensor_id", "stable_record_key", name="uq_passive_identity_stable_key"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "capture_segment_id"],
            ["sensors.tenant_id", "sensors.id", "sensors.capture_segment_id"],
            name="fk_passive_identity_sensor_segment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "accepted_credential_id"],
            [
                "sensor_credentials.tenant_id",
                "sensor_credentials.sensor_id",
                "sensor_credentials.id",
            ],
            name="fk_passive_identity_credential",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_passive_identity_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "binding_revision_id", "binding_id"],
            [
                "device_hardware_binding_revisions.tenant_id",
                "device_hardware_binding_revisions.id",
                "device_hardware_binding_revisions.binding_id",
            ],
            name="fk_passive_identity_binding_revision",
            ondelete="RESTRICT",
        ),
        CheckConstraint("identity_fingerprint_version = 1", name="versions"),
        CheckConstraint(
            "fingerprint ~ '^[a-f0-9]{64}$' AND record_hash ~ '^[a-f0-9]{64}$'", name="digests"
        ),
        CheckConstraint("stable_record_key ~ '^[A-Za-z0-9_.:-]{1,128}$'", name="stable_key"),
        CheckConstraint("source_event_id ~ '^[A-Za-z0-9]{1,128}$'", name="source_key"),
        CheckConstraint(MAC_PATTERN, name="synthetic_mac"),
        CheckConstraint("observation_kind IN ('dhcp_lease','arp_observation')", name="kind"),
        CheckConstraint(
            "(observation_kind = 'dhcp_lease' AND lease_seconds BETWEEN 60 AND 604800) OR "
            "(observation_kind = 'arp_observation' AND lease_seconds IS NULL)",
            name="lease_shape",
        ),
        CheckConstraint(
            "masklen(ip) = CASE family(ip) WHEN 4 THEN 32 ELSE 128 END", name="host_address"
        ),
        CheckConstraint("time_quality IN ('normal','skew_suspected')", name="time_quality"),
        CheckConstraint(
            "(device_id IS NOT NULL AND binding_id IS NOT NULL AND binding_revision_id IS NOT NULL "
            "AND identity_method = observation_kind "
            "AND identity_confidence = CASE observation_kind WHEN 'dhcp_lease' THEN 'medium' "
            "ELSE 'low' END) OR "
            "(device_id IS NULL AND binding_id IS NULL AND binding_revision_id IS NULL "
            "AND identity_method = 'unresolved' AND identity_confidence = 'unknown')",
            name="identity_binding",
        ),
        Index("ix_passive_identity_tenant_observed", "tenant_id", "observed_at", "id"),
        Index(
            "ix_passive_identity_segment_ip", "tenant_id", "capture_segment_id", "ip", "observed_at"
        ),
        Index(
            "ix_passive_identity_segment_mac",
            "tenant_id",
            "capture_segment_id",
            "mac",
            "observed_at",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    sensor_id: Mapped[UUID]
    capture_segment_id: Mapped[UUID]
    accepted_credential_id: Mapped[UUID]
    identity_fingerprint_version: Mapped[int] = mapped_column(Integer)
    source_event_id: Mapped[str] = mapped_column(String(128))
    stable_record_key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    record_hash: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    time_quality: Mapped[str] = mapped_column(String(16))
    observation_kind: Mapped[str] = mapped_column(String(16))
    mac: Mapped[str] = mapped_column(String(17))
    ip: Mapped[IPv4Address | IPv6Address] = mapped_column(INET)
    lease_seconds: Mapped[int | None] = mapped_column(Integer)
    device_id: Mapped[UUID | None]
    binding_id: Mapped[UUID | None]
    binding_revision_id: Mapped[UUID | None]
    identity_method: Mapped[str] = mapped_column(String(16))
    identity_confidence: Mapped[str] = mapped_column(String(7))


class DeviceHardwareBinding(Base):
    """An approved claim that a synthetic MAC identifies a device on one capture segment."""

    __tablename__ = "device_hardware_bindings"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_device_hardware_bindings_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "capture_segment_id", "mac", name="uq_device_hardware_bindings_segment_mac"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_device_hardware_bindings_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_device_hardware_bindings_segment",
            ondelete="RESTRICT",
        ),
        CheckConstraint(MAC_PATTERN, name="synthetic_mac"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_device_hardware_bindings_device", "tenant_id", "device_id", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    device_id: Mapped[UUID]
    capture_segment_id: Mapped[UUID]
    mac: Mapped[str] = mapped_column(String(17))
    version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DeviceHardwareBindingRevision(Base):
    __tablename__ = "device_hardware_binding_revisions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_device_binding_revisions_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "id", "binding_id", name="uq_device_binding_revisions_parent_binding"
        ),
        UniqueConstraint(
            "tenant_id", "binding_id", "version", name="uq_device_binding_revisions_version"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "binding_id"],
            ["device_hardware_bindings.tenant_id", "device_hardware_bindings.id"],
            name="fk_device_binding_revisions_binding",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_device_binding_revisions_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("state IN ('active','retired')", name="state"),
        CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from", name="interval_order"
        ),
        CheckConstraint("effective_from >= recorded_at", name="not_backdated"),
        CheckConstraint("length(trim(rationale)) BETWEEN 10 AND 500", name="rationale_length"),
        Index("ix_device_binding_revisions_time", "tenant_id", "binding_id", "effective_from"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    binding_id: Mapped[UUID]
    version: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(7))
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rationale: Mapped[str] = mapped_column(String(500))
    actor_user_id: Mapped[UUID]
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IdentityRuleEvaluation(Base):
    """Immutable ID-001/ID-002 decision per observation; matched rows are alert evidence."""

    __tablename__ = "identity_rule_evaluations"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "observation_id",
            "rule_id",
            "rule_version",
            name="uq_identity_evaluations_observation_rule",
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            "device_id",
            "rule_id",
            "rule_version",
            "eval_outcome",
            name="uq_identity_evaluations_device_binding",
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            "capture_segment_id",
            "subject_ip",
            "rule_id",
            "rule_version",
            "eval_outcome",
            name="uq_identity_evaluations_segment_binding",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "observation_id", "capture_segment_id"],
            [
                "passive_identity_observations.tenant_id",
                "passive_identity_observations.id",
                "passive_identity_observations.capture_segment_id",
            ],
            name="fk_identity_evaluations_observation",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_identity_evaluations_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "binding_revision_id"],
            [
                "device_hardware_binding_revisions.tenant_id",
                "device_hardware_binding_revisions.id",
            ],
            name="fk_identity_evaluations_binding_revision",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["rule_id", "rule_version", "rule_spec_sha256"],
            [
                "rule_definitions.rule_id",
                "rule_definitions.version",
                "rule_definitions.spec_sha256",
            ],
            name="fk_identity_evaluations_rule",
            ondelete="RESTRICT",
        ),
        CheckConstraint("rule_id IN ('ID-001','ID-002') AND rule_version = 1", name="rule"),
        CheckConstraint(
            "eval_outcome IN ('matched','not_matched','not_applicable')", name="outcome"
        ),
        CheckConstraint(EVALUATION_SHAPE, name="decision_shape"),
        CheckConstraint(
            "witness IS NULL OR (jsonb_typeof(witness) = 'object' "
            "AND pg_column_size(witness) <= 4096)",
            name="witness_bound",
        ),
        Index("ix_identity_evaluations_tenant_time", "tenant_id", "evaluated_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    observation_id: Mapped[UUID]
    capture_segment_id: Mapped[UUID]
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    rule_spec_sha256: Mapped[str] = mapped_column(String(64))
    subject_kind: Mapped[str] = mapped_column(String(16))
    device_id: Mapped[UUID | None]
    subject_ip: Mapped[IPv4Address | IPv6Address] = mapped_column(INET)
    binding_revision_id: Mapped[UUID | None]
    eval_outcome: Mapped[str] = mapped_column(String(14))
    eval_reason: Mapped[str] = mapped_column(String(32))
    witness: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
