"""Generic signal alerts, typed evidence and automatic incident groups (ADR-0060).

NET and SYS keep their own tables. Every other rule family (DNS-001 today, identity rules in F2)
writes only these tables, so one registry, one list merge and one workflow cover all of them.
Severity, evidence confidence and identity confidence stay separate columns; a per-rule
classification CHECK pins each rule's exact shape (NET-004 precedent, migration 0032).
"""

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
    text,
)
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base

# One branch per rule (migration 0045 added ID-001 and ID-002).
CLASSIFICATION = (
    "(rule_id = 'DNS-001' AND rule_version = 1 AND family = 'dns' AND subject_kind = 'device' "
    "AND severity = 'low' AND evidence_confidence = 'high' AND identity_confidence = 'high') OR "
    "(rule_id = 'ID-001' AND rule_version = 1 AND family = 'identity' "
    "AND subject_kind = 'device' AND severity = 'low' AND evidence_confidence = 'high' "
    "AND identity_confidence IN ('medium','low')) OR "
    "(rule_id = 'ID-002' AND rule_version = 1 AND family = 'identity' "
    "AND subject_kind = 'segment_address' AND severity = 'medium' "
    "AND evidence_confidence = 'medium' AND identity_confidence = 'unknown')"
)
SUBJECT_SHAPE = (
    "(subject_kind = 'device' AND device_id IS NOT NULL AND capture_segment_id IS NULL "
    "AND subject_ip IS NULL) OR (subject_kind = 'segment_address' AND device_id IS NULL "
    "AND capture_segment_id IS NOT NULL AND subject_ip IS NOT NULL)"
)
SEVERITY_SHAPE = (
    "severity IN ('low','medium') AND evidence_confidence IN ('high','medium') "
    "AND identity_confidence IN ('high','medium','low','unknown')"
)
FAMILY_SHAPE = "family IN ('dns','identity')"
EVIDENCE_REF = (
    "(evidence_kind = 'dns_observation' AND dns_observation_id IS NOT NULL "
    "AND identity_evaluation_id IS NULL AND device_id IS NOT NULL "
    "AND capture_segment_id IS NULL AND subject_ip IS NULL) OR "
    "(evidence_kind = 'identity_evaluation' AND identity_evaluation_id IS NOT NULL "
    "AND dns_observation_id IS NULL AND ("
    "(rule_id = 'ID-001' AND device_id IS NOT NULL AND capture_segment_id IS NULL "
    "AND subject_ip IS NULL) OR "
    "(rule_id = 'ID-002' AND device_id IS NULL AND capture_segment_id IS NOT NULL "
    "AND subject_ip IS NOT NULL)))"
)


class SignalAlert(Base):
    __tablename__ = "signal_alerts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_signal_alerts_tenant_id"),
        UniqueConstraint("tenant_id", "id", "family", name="uq_signal_alerts_family_binding"),
        UniqueConstraint("tenant_id", "id", "device_id", name="uq_signal_alerts_device_binding"),
        UniqueConstraint(
            "tenant_id", "id", "rule_id", "rule_version", name="uq_signal_alerts_rule_binding"
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            "capture_segment_id",
            "subject_ip",
            name="uq_signal_alerts_segment_binding",
        ),
        Index(
            "uq_signal_alerts_device_group",
            "tenant_id",
            "rule_id",
            "rule_version",
            "device_id",
            "bucket_at",
            unique=True,
            postgresql_where=text("subject_kind = 'device' AND evidence_expiry_id IS NULL"),
        ),
        Index(
            "uq_signal_alerts_segment_group",
            "tenant_id",
            "rule_id",
            "rule_version",
            "capture_segment_id",
            "subject_ip",
            "bucket_at",
            unique=True,
            postgresql_where=text(
                "subject_kind = 'segment_address' AND evidence_expiry_id IS NULL"
            ),
        ),
        CheckConstraint(
            "(evidence_expiry_id IS NULL) = (expired_incident_id IS NULL)",
            name="expiry_group_shape",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "expired_incident_id", "id"],
            [
                "signal_incident_alerts.tenant_id",
                "signal_incident_alerts.incident_id",
                "signal_incident_alerts.alert_id",
            ],
            name="fk_signal_alerts_expired_membership",
            use_alter=True,
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "expired_incident_id", "evidence_expiry_id"],
            [
                "signal_incidents.tenant_id",
                "signal_incidents.id",
                "signal_incidents.evidence_expiry_id",
            ],
            name="fk_signal_alerts_expiry_group",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_signal_alerts_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_signal_alerts_segment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["rule_id", "rule_version", "spec_sha256"],
            [
                "rule_definitions.rule_id",
                "rule_definitions.version",
                "rule_definitions.spec_sha256",
            ],
            name="fk_signal_alerts_rule",
            ondelete="RESTRICT",
        ),
        CheckConstraint(FAMILY_SHAPE, name="family"),
        CheckConstraint(SUBJECT_SHAPE, name="subject_shape"),
        CheckConstraint(SEVERITY_SHAPE, name="severity_shape"),
        CheckConstraint(CLASSIFICATION, name="classification"),
        CheckConstraint("spec_sha256 ~ '^[a-f0-9]{64}$'", name="spec_digest"),
        CheckConstraint("match_count >= 1", name="match_count"),
        CheckConstraint("last_seen_at >= first_seen_at AND updated_at >= created_at", name="times"),
        Index("ix_signal_alerts_tenant_time", "tenant_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    family: Mapped[str] = mapped_column(String(16))
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    spec_sha256: Mapped[str] = mapped_column(String(64))
    subject_kind: Mapped[str] = mapped_column(String(16))
    device_id: Mapped[UUID | None]
    capture_segment_id: Mapped[UUID | None]
    subject_ip: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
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
    evidence_expiry_id: Mapped[UUID | None]
    expired_incident_id: Mapped[UUID | None]


class SignalAlertEvidence(Base):
    """One typed reference per evidence kind; only matched decisions for the same subject."""

    __tablename__ = "signal_alert_evidence"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "alert_id", "rule_id", "rule_version"],
            [
                "signal_alerts.tenant_id",
                "signal_alerts.id",
                "signal_alerts.rule_id",
                "signal_alerts.rule_version",
            ],
            name="fk_signal_evidence_alert",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "alert_id", "device_id"],
            ["signal_alerts.tenant_id", "signal_alerts.id", "signal_alerts.device_id"],
            name="fk_signal_evidence_alert_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "dns_observation_id",
                "device_id",
                "rule_id",
                "rule_version",
                "evaluation_outcome",
            ],
            [
                "dns_observations.tenant_id",
                "dns_observations.id",
                "dns_observations.device_id",
                "dns_observations.rule_id",
                "dns_observations.rule_version",
                "dns_observations.eval_outcome",
            ],
            name="fk_signal_evidence_dns_observation",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "identity_evaluation_id",
                "device_id",
                "rule_id",
                "rule_version",
                "evaluation_outcome",
            ],
            [
                "identity_rule_evaluations.tenant_id",
                "identity_rule_evaluations.id",
                "identity_rule_evaluations.device_id",
                "identity_rule_evaluations.rule_id",
                "identity_rule_evaluations.rule_version",
                "identity_rule_evaluations.eval_outcome",
            ],
            name="fk_signal_evidence_identity_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "identity_evaluation_id",
                "capture_segment_id",
                "subject_ip",
                "rule_id",
                "rule_version",
                "evaluation_outcome",
            ],
            [
                "identity_rule_evaluations.tenant_id",
                "identity_rule_evaluations.id",
                "identity_rule_evaluations.capture_segment_id",
                "identity_rule_evaluations.subject_ip",
                "identity_rule_evaluations.rule_id",
                "identity_rule_evaluations.rule_version",
                "identity_rule_evaluations.eval_outcome",
            ],
            name="fk_signal_evidence_identity_segment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "alert_id", "capture_segment_id", "subject_ip"],
            [
                "signal_alerts.tenant_id",
                "signal_alerts.id",
                "signal_alerts.capture_segment_id",
                "signal_alerts.subject_ip",
            ],
            name="fk_signal_evidence_alert_segment",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "dns_observation_id", "rule_id", name="uq_signal_evidence_dns_observation"
        ),
        UniqueConstraint(
            "tenant_id",
            "identity_evaluation_id",
            "rule_id",
            name="uq_signal_evidence_identity_evaluation",
        ),
        CheckConstraint("evaluation_outcome = 'matched'", name="positive_only"),
        CheckConstraint(EVIDENCE_REF, name="typed_ref"),
        Index("ix_signal_evidence_alert", "tenant_id", "alert_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    alert_id: Mapped[UUID]
    evidence_kind: Mapped[str] = mapped_column(String(24))
    dns_observation_id: Mapped[UUID | None]
    identity_evaluation_id: Mapped[UUID | None]
    device_id: Mapped[UUID | None]
    capture_segment_id: Mapped[UUID | None]
    subject_ip: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    evaluation_outcome: Mapped[str] = mapped_column(String(14))


class SignalIncident(Base):
    __tablename__ = "signal_incidents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_signal_incidents_tenant_id"),
        UniqueConstraint("tenant_id", "id", "family", name="uq_signal_incidents_family_binding"),
        UniqueConstraint("tenant_id", "id", "device_id", name="uq_signal_incidents_device_binding"),
        Index(
            "uq_signal_incidents_device_group",
            "tenant_id",
            "family",
            "device_id",
            "bucket_at",
            unique=True,
            postgresql_where=text("subject_kind = 'device' AND evidence_expiry_id IS NULL"),
        ),
        Index(
            "uq_signal_incidents_segment_group",
            "tenant_id",
            "family",
            "capture_segment_id",
            "subject_ip",
            "bucket_at",
            unique=True,
            postgresql_where=text(
                "subject_kind = 'segment_address' AND evidence_expiry_id IS NULL"
            ),
        ),
        UniqueConstraint(
            "tenant_id", "id", "evidence_expiry_id", name="uq_signal_incidents_expiry_group"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "id", "evidence_expiry_id"],
            [
                "positive_evidence_expiry_cases.tenant_id",
                "positive_evidence_expiry_cases.incident_id",
                "positive_evidence_expiry_cases.expiry_id",
            ],
            name="fk_signal_incidents_expiry_case",
            use_alter=True,
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_signal_incidents_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "capture_segment_id"],
            ["capture_segments.tenant_id", "capture_segments.id"],
            name="fk_signal_incidents_segment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "assigned_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_signal_incidents_assignee",
            ondelete="RESTRICT",
        ),
        CheckConstraint(FAMILY_SHAPE, name="family"),
        CheckConstraint(SUBJECT_SHAPE, name="subject_shape"),
        CheckConstraint(
            "status IN ('open','under_review','resolved') AND version >= 1", name="lifecycle"
        ),
        CheckConstraint(
            "(status = 'resolved' AND resolved_at IS NOT NULL AND resolution_reason IS NOT NULL "
            "AND length(trim(resolution_reason)) BETWEEN 10 AND 500) OR "
            "(status <> 'resolved' AND resolved_at IS NULL AND resolution_reason IS NULL)",
            name="resolution_shape",
        ),
        CheckConstraint(
            "severity_max IN ('low','medium') AND last_seen_at >= first_seen_at",
            name="severity_interval",
        ),
        CheckConstraint("alert_count >= 1", name="alert_count"),
        Index("ix_signal_incidents_tenant_time", "tenant_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    family: Mapped[str] = mapped_column(String(16))
    subject_kind: Mapped[str] = mapped_column(String(16))
    device_id: Mapped[UUID | None]
    capture_segment_id: Mapped[UUID | None]
    subject_ip: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
    bucket_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))
    severity_max: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(String(600))
    alert_count: Mapped[int] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer)
    assigned_user_id: Mapped[UUID | None]
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_reason: Mapped[str | None] = mapped_column(String(500))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evidence_expiry_id: Mapped[UUID | None]


class SignalIncidentAlert(Base):
    __tablename__ = "signal_incident_alerts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "incident_id", "family"],
            ["signal_incidents.tenant_id", "signal_incidents.id", "signal_incidents.family"],
            name="fk_signal_incident_alerts_incident",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "alert_id", "family"],
            ["signal_alerts.tenant_id", "signal_alerts.id", "signal_alerts.family"],
            name="fk_signal_incident_alerts_alert",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "incident_id", "device_id"],
            [
                "signal_incidents.tenant_id",
                "signal_incidents.id",
                "signal_incidents.device_id",
            ],
            name="fk_signal_incident_alerts_incident_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "alert_id", "device_id"],
            ["signal_alerts.tenant_id", "signal_alerts.id", "signal_alerts.device_id"],
            name="fk_signal_incident_alerts_alert_device",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "alert_id", name="uq_signal_incident_alerts_alert"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    incident_id: Mapped[UUID] = mapped_column(primary_key=True)
    alert_id: Mapped[UUID] = mapped_column(primary_key=True)
    family: Mapped[str] = mapped_column(String(16))
    device_id: Mapped[UUID | None]
