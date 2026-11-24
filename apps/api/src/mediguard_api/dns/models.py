"""Synthetic DNS observations, DNS-001 alerts and their evidence links (ADR-0047)."""

from datetime import datetime
from ipaddress import IPv4Address, IPv6Address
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
from sqlalchemy.dialects.postgresql import ARRAY, INET
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class DnsObservation(Base):
    """Allowlisted dns.log facts. No payload, no source port, no TTLs, no free-text answers."""

    __tablename__ = "dns_observations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_dns_observations_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "sensor_id", "fingerprint", name="uq_dns_observations_fingerprint"
        ),
        UniqueConstraint(
            "tenant_id", "sensor_id", "stable_record_key", name="uq_dns_observations_stable_key"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "capture_segment_id"],
            ["sensors.tenant_id", "sensors.id", "sensors.capture_segment_id"],
            name="fk_dns_observations_sensor_segment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id", "accepted_credential_id"],
            [
                "sensor_credentials.tenant_id",
                "sensor_credentials.sensor_id",
                "sensor_credentials.id",
            ],
            name="fk_dns_observations_credential",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_dns_observations_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "mapping_revision_id", "mapping_id"],
            ["mapping_revisions.tenant_id", "mapping_revisions.id", "mapping_revisions.mapping_id"],
            name="fk_dns_observations_mapping_revision",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "baseline_revision_id"],
            ["baseline_revisions.tenant_id", "baseline_revisions.id"],
            name="fk_dns_observations_baseline_revision",
            ondelete="RESTRICT",
        ),
        CheckConstraint("dns_fingerprint_version = 1", name="versions"),
        CheckConstraint(
            "fingerprint ~ '^[a-f0-9]{64}$' AND record_hash ~ '^[a-f0-9]{64}$' "
            "AND rule_spec_sha256 ~ '^[a-f0-9]{64}$'",
            name="digests",
        ),
        CheckConstraint("stable_record_key ~ '^[A-Za-z0-9_.:-]{1,128}$'", name="stable_key"),
        CheckConstraint("source_event_id ~ '^[A-Za-z0-9]{1,128}$'", name="source_key"),
        CheckConstraint("responder_port BETWEEN 0 AND 65535", name="ports"),
        CheckConstraint("transport IN ('tcp','udp')", name="transport"),
        CheckConstraint("qtype IN ('A','AAAA','CNAME','PTR','SRV')", name="qtype"),
        CheckConstraint(
            "rcode IS NULL OR rcode IN "
            "('NOERROR','FORMERR','SERVFAIL','NXDOMAIN','NOTIMP','REFUSED')",
            name="rcode",
        ),
        CheckConstraint(
            "length(query) BETWEEN 1 AND 253 AND query = lower(query) "
            "AND query ~ '^[a-z0-9_.-]+$' AND query !~ '[.][.]' "
            "AND (query ~ '(^|[.])(test|example|invalid)$' "
            "OR (qtype = 'PTR' AND query ~ '(^|[.])(in-addr|ip6)[.]arpa$'))",
            name="reserved_query",
        ),
        CheckConstraint("cardinality(answers) <= 8", name="answers_bound"),
        CheckConstraint("time_quality IN ('normal','skew_suspected')", name="time_quality"),
        CheckConstraint(
            "masklen(origin_ip) = CASE family(origin_ip) WHEN 4 THEN 32 ELSE 128 END "
            "AND masklen(responder_ip) = CASE family(responder_ip) WHEN 4 THEN 32 ELSE 128 END",
            name="host_addresses",
        ),
        CheckConstraint(
            "identity_status IN ('resolved','unknown','ambiguous')", name="identity_status"
        ),
        CheckConstraint(
            "(identity_status = 'resolved' AND device_id IS NOT NULL AND mapping_id IS NOT NULL "
            "AND mapping_revision_id IS NOT NULL AND identity_method = 'static_ip' "
            "AND identity_confidence IN ('high','medium','low')) OR "
            "(identity_status <> 'resolved' AND device_id IS NULL AND mapping_id IS NULL "
            "AND mapping_revision_id IS NULL AND identity_method = 'unresolved' "
            "AND identity_confidence = 'unknown' AND baseline_revision_id IS NULL)",
            name="identity_binding",
        ),
        CheckConstraint(
            "baseline_reason IN ('active','missing','not_yet_effective','retired','expired',"
            "'inventory_archived','identity_unresolved')",
            name="baseline_reason",
        ),
        CheckConstraint(
            "baseline_reason <> 'active' OR baseline_revision_id IS NOT NULL",
            name="active_baseline",
        ),
        CheckConstraint("rule_id = 'DNS-001' AND rule_version = 1", name="rule"),
        CheckConstraint(
            "eval_outcome IN ('matched','not_matched','not_applicable') AND eval_reason IN "
            "('identity_unresolved','identity_not_high','baseline_not_active',"
            "'domain_baseline_not_configured','within_approved_domains','domain_not_approved')",
            name="evaluation",
        ),
        CheckConstraint(
            "(eval_outcome = 'matched' AND eval_reason = 'domain_not_approved' "
            "AND device_id IS NOT NULL) OR "
            "(eval_outcome = 'not_matched' AND eval_reason = 'within_approved_domains') OR "
            "(eval_outcome = 'not_applicable' AND eval_reason IN ('identity_unresolved',"
            "'identity_not_high','baseline_not_active','domain_baseline_not_configured'))",
            name="decision_shape",
        ),
        Index("ix_dns_observations_tenant_observed", "tenant_id", "observed_at", "id"),
        Index("ix_dns_observations_tenant_received", "tenant_id", "received_at", "id"),
        Index("ix_dns_observations_tenant_origin", "tenant_id", "origin_ip", "observed_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    sensor_id: Mapped[UUID]
    capture_segment_id: Mapped[UUID]
    accepted_credential_id: Mapped[UUID]
    dns_fingerprint_version: Mapped[int] = mapped_column(Integer)
    source_event_id: Mapped[str] = mapped_column(String(128))
    stable_record_key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    record_hash: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    time_quality: Mapped[str] = mapped_column(String(16))
    origin_ip: Mapped[IPv4Address | IPv6Address] = mapped_column(INET)
    responder_ip: Mapped[IPv4Address | IPv6Address] = mapped_column(INET)
    responder_port: Mapped[int] = mapped_column(Integer)
    transport: Mapped[str] = mapped_column(String(3))
    query: Mapped[str] = mapped_column(String(253))
    qtype: Mapped[str] = mapped_column(String(5))
    rcode: Mapped[str | None] = mapped_column(String(8))
    answers: Mapped[list[IPv4Address | IPv6Address]] = mapped_column(ARRAY(INET))
    identity_status: Mapped[str] = mapped_column(String(9))
    device_id: Mapped[UUID | None]
    mapping_id: Mapped[UUID | None]
    mapping_revision_id: Mapped[UUID | None]
    identity_method: Mapped[str] = mapped_column(String(12))
    identity_confidence: Mapped[str] = mapped_column(String(7))
    baseline_revision_id: Mapped[UUID | None]
    baseline_reason: Mapped[str] = mapped_column(String(20))
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    rule_spec_sha256: Mapped[str] = mapped_column(String(64))
    eval_outcome: Mapped[str] = mapped_column(String(14))
    eval_reason: Mapped[str] = mapped_column(String(32))
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DnsAlert(Base):
    """DNS-001 v1: severity low, evidence confidence high, grouped per device per 300s bucket."""

    __tablename__ = "dns_alerts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_dns_alerts_tenant_id_id"),
        UniqueConstraint("tenant_id", "device_id", "bucket_at", name="uq_dns_alerts_group"),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_dns_alerts_device",
            ondelete="RESTRICT",
        ),
        CheckConstraint("rule_id = 'DNS-001' AND rule_version = 1", name="rule"),
        CheckConstraint("spec_sha256 ~ '^[a-f0-9]{64}$'", name="spec_digest"),
        CheckConstraint(
            "severity = 'low' AND evidence_confidence = 'high' AND identity_confidence = 'high'",
            name="v1_classification",
        ),
        CheckConstraint("match_count >= 1", name="match_count"),
        CheckConstraint("last_seen_at >= first_seen_at AND updated_at >= created_at", name="times"),
        Index("ix_dns_alerts_tenant_time", "tenant_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    device_id: Mapped[UUID]
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    spec_sha256: Mapped[str] = mapped_column(String(64))
    bucket_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    severity: Mapped[str] = mapped_column(String(8))
    evidence_confidence: Mapped[str] = mapped_column(String(7))
    identity_confidence: Mapped[str] = mapped_column(String(7))
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(600))
    match_count: Mapped[int] = mapped_column(Integer)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DnsAlertMatch(Base):
    __tablename__ = "dns_alert_matches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "alert_id"],
            ["dns_alerts.tenant_id", "dns_alerts.id"],
            name="fk_dns_alert_matches_alert",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "observation_id"],
            ["dns_observations.tenant_id", "dns_observations.id"],
            name="fk_dns_alert_matches_observation",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "observation_id", name="uq_dns_alert_matches_observation"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    alert_id: Mapped[UUID] = mapped_column(primary_key=True)
    observation_id: Mapped[UUID] = mapped_column(primary_key=True)
