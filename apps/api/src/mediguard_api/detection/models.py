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
from mediguard_api.detection.leases import LeaseFields, lease_checks


class RuleDefinition(Base):
    __tablename__ = "rule_definitions"
    __table_args__ = (
        UniqueConstraint("rule_id", "version", "spec_sha256", name="uq_rules_digest"),
        CheckConstraint(
            "rule_id IN ('NET-001','NET-002','NET-003','NET-004','SYS-001','DNS-001',"
            "'ID-001','ID-002') AND version = 1",
            name="known_version",
        ),
        CheckConstraint(
            "spec_sha256 ~ '^[a-f0-9]{64}$' AND octet_length(spec_json) BETWEEN 2 AND 4096",
            name="spec_bound",
        ),
    )
    rule_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    spec_json: Mapped[str] = mapped_column(String(4096))
    spec_sha256: Mapped[str] = mapped_column(String(64))


class RuleTask(LeaseFields, Base):
    __tablename__ = "rule_tasks"
    __table_args__ = (
        CheckConstraint(
            "rule_id IN ('NET-001','NET-002','NET-003','NET-004')", name="network_rule"
        ),
        Index(
            "ix_rule_tasks_source_dependency",
            "tenant_id",
            "source_session_id",
            "rule_id",
            "kind",
            "state",
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            "event_id",
            "rule_id",
            "rule_version",
            "spec_sha256",
            name="uq_rule_tasks_evaluation_binding",
        ),
        UniqueConstraint(
            "tenant_id", "event_id", "rule_id", "rule_version", name="uq_rule_tasks_event_rule"
        ),
        UniqueConstraint(
            "tenant_id",
            "completion_id",
            "rule_id",
            "rule_version",
            name="uq_rule_tasks_completion_rule",
        ),
        ForeignKeyConstraint(
            ["rule_id", "rule_version", "spec_sha256"],
            [
                "rule_definitions.rule_id",
                "rule_definitions.version",
                "rule_definitions.spec_sha256",
            ],
            name="fk_tasks_rule",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "parent_job_id", "source_session_id"],
            [
                "evaluation_jobs.tenant_id",
                "evaluation_jobs.id",
                "evaluation_jobs.source_session_id",
            ],
            name="fk_tasks_parent",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "parent_job_id", "source_session_id", "event_id"],
            [
                "evaluation_jobs.tenant_id",
                "evaluation_jobs.id",
                "evaluation_jobs.source_session_id",
                "evaluation_jobs.event_id",
            ],
            name="fk_tasks_parent_event",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "parent_job_id", "source_session_id", "completion_id"],
            [
                "evaluation_jobs.tenant_id",
                "evaluation_jobs.id",
                "evaluation_jobs.source_session_id",
                "evaluation_jobs.completion_id",
            ],
            name="fk_tasks_parent_completion",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "event_id", "source_session_id"],
            ["network_events.tenant_id", "network_events.id", "network_events.source_session_id"],
            name="fk_tasks_event",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "completion_id", "source_session_id"],
            [
                "source_completions.tenant_id",
                "source_completions.id",
                "source_completions.source_session_id",
            ],
            name="fk_tasks_completion",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(kind = 'event' AND event_id IS NOT NULL AND completion_id IS NULL) OR "
            "(kind = 'finalize_source' AND event_id IS NULL AND completion_id IS NOT NULL "
            "AND rule_id = 'NET-003')",
            name="kind_shape",
        ),
        *lease_checks("done"),
        Index("ix_rule_tasks_ready", "tenant_id", "state", "available_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    parent_job_id: Mapped[UUID]
    source_session_id: Mapped[UUID]
    event_id: Mapped[UUID | None]
    completion_id: Mapped[UUID | None]
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    spec_sha256: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RuleEvaluation(Base):
    __tablename__ = "rule_evaluations"
    __table_args__ = (
        CheckConstraint(
            "rule_id IN ('NET-001','NET-002','NET-003','NET-004')", name="network_rule"
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            "event_id",
            "rule_id",
            "rule_version",
            name="uq_evaluations_anchor_binding",
        ),
        UniqueConstraint("tenant_id", "task_id", name="uq_evaluations_task"),
        UniqueConstraint(
            "tenant_id", "event_id", "rule_id", "rule_version", name="uq_evaluations_event_rule"
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            "device_id",
            "rule_id",
            "rule_version",
            "outcome",
            name="uq_evaluations_match_binding",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "task_id", "event_id", "rule_id", "rule_version", "spec_sha256"],
            [
                "rule_tasks.tenant_id",
                "rule_tasks.id",
                "rule_tasks.event_id",
                "rule_tasks.rule_id",
                "rule_tasks.rule_version",
                "rule_tasks.spec_sha256",
            ],
            name="fk_evaluations_task",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "event_id", "device_id"],
            ["network_events.tenant_id", "network_events.id", "network_events.device_id"],
            name="fk_evaluations_event_device",
            ondelete="RESTRICT",
        ),
        CheckConstraint("outcome IN ('matched','not_matched','not_applicable')", name="outcome"),
        CheckConstraint(
            "reason IN ('identity_unresolved','identity_not_high',"
            "'baseline_not_active','within_baseline','peer_not_approved',"
            "'port_transport_not_approved','failure_threshold',"
            "'below_failure_threshold','not_failure','not_tcp','late_excluded',"
            "'skew_excluded','connection_byte_limit_exceeded',"
            "'within_connection_byte_limit','connection_counters_unavailable',"
            "'volume_not_configured')",
            name="reason",
        ),
        CheckConstraint(
            "(rule_id <> 'NET-004' AND ((outcome = 'matched' AND device_id IS NOT NULL "
            "AND reason IN ('peer_not_approved','port_transport_not_approved',"
            "'failure_threshold')) OR (outcome = 'not_matched' AND reason IN "
            "('within_baseline','below_failure_threshold')) OR (outcome = "
            "'not_applicable' AND reason IN ('identity_unresolved','identity_not_high',"
            "'baseline_not_active','not_failure','not_tcp','late_excluded',"
            "'skew_excluded')))) OR (rule_id = 'NET-004' AND ((outcome = 'matched' AND "
            "device_id IS NOT NULL AND reason = 'connection_byte_limit_exceeded') OR "
            "(outcome = 'not_matched' AND reason = 'within_connection_byte_limit') OR "
            "(outcome = 'not_applicable' AND reason IN ('identity_unresolved',"
            "'identity_not_high','baseline_not_active',"
            "'connection_counters_unavailable','volume_not_configured'))))",
            name="decision_shape",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    task_id: Mapped[UUID]
    event_id: Mapped[UUID]
    device_id: Mapped[UUID | None]
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    spec_sha256: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(32))
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NetworkAlert(Base):
    __tablename__ = "network_alerts"
    __table_args__ = (
        CheckConstraint(
            "rule_id IN ('NET-001','NET-002','NET-003','NET-004')", name="network_rule"
        ),
        UniqueConstraint("tenant_id", "id", name="uq_alerts_tenant_id"),
        UniqueConstraint(
            "tenant_id",
            "id",
            "device_id",
            "rule_id",
            "rule_version",
            name="uq_alerts_match_binding",
        ),
        UniqueConstraint("tenant_id", "id", "device_id", name="uq_alerts_incident_binding"),
        Index(
            "uq_alerts_active_group",
            "tenant_id",
            "device_id",
            "responder_ip",
            "responder_port",
            "transport",
            "rule_id",
            "rule_version",
            "bucket_at",
            unique=True,
            postgresql_where=text("evidence_expiry_id IS NULL"),
        ),
        CheckConstraint(
            "(evidence_expiry_id IS NULL) = (expired_incident_id IS NULL)",
            name="expiry_group_shape",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "expired_incident_id", "id"],
            [
                "incident_alerts.tenant_id",
                "incident_alerts.incident_id",
                "incident_alerts.alert_id",
            ],
            name="fk_alerts_expired_incident_membership",
            use_alter=True,
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "expired_incident_id", "evidence_expiry_id"],
            [
                "network_incidents.tenant_id",
                "network_incidents.id",
                "network_incidents.evidence_expiry_id",
            ],
            name="fk_alerts_expiry_group",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_alerts_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["rule_id", "rule_version", "spec_sha256"],
            [
                "rule_definitions.rule_id",
                "rule_definitions.version",
                "rule_definitions.spec_sha256",
            ],
            name="fk_alerts_rule",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "severity = 'medium' AND evidence_confidence = 'high' AND identity_confidence = 'high'",
            name="v1_confidence",
        ),
        CheckConstraint(
            "transport IN ('tcp','udp','icmp','unknown') AND responder_port BETWEEN 0 AND 65535",
            name="endpoint",
        ),
        CheckConstraint("last_seen_at >= first_seen_at", name="source_interval"),
        CheckConstraint("match_count >= 1", name="match_count"),
        Index("ix_alerts_tenant_time", "tenant_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    device_id: Mapped[UUID]
    responder_ip: Mapped[IPv4Address | IPv6Address] = mapped_column(INET)
    responder_port: Mapped[int] = mapped_column(Integer)
    transport: Mapped[str] = mapped_column(String(7))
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

    evidence_expiry_id: Mapped[UUID | None]
    expired_incident_id: Mapped[UUID | None]


class AlertMatch(Base):
    __tablename__ = "alert_matches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "alert_id", "device_id", "rule_id", "rule_version"],
            [
                "network_alerts.tenant_id",
                "network_alerts.id",
                "network_alerts.device_id",
                "network_alerts.rule_id",
                "network_alerts.rule_version",
            ],
            name="fk_matches_alert",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "evaluation_id",
                "device_id",
                "rule_id",
                "rule_version",
                "evaluation_outcome",
            ],
            [
                "rule_evaluations.tenant_id",
                "rule_evaluations.id",
                "rule_evaluations.device_id",
                "rule_evaluations.rule_id",
                "rule_evaluations.rule_version",
                "rule_evaluations.outcome",
            ],
            name="fk_matches_evaluation",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "evaluation_id", name="uq_matches_evaluation"),
        CheckConstraint("evaluation_outcome = 'matched'", name="positive_only"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    alert_id: Mapped[UUID] = mapped_column(primary_key=True)
    evaluation_id: Mapped[UUID] = mapped_column(primary_key=True)
    device_id: Mapped[UUID]
    rule_id: Mapped[str] = mapped_column(String(16))
    rule_version: Mapped[int] = mapped_column(Integer)
    evaluation_outcome: Mapped[str] = mapped_column(String(16))


class NetworkIncident(Base):
    __tablename__ = "network_incidents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_incidents_tenant_id"),
        UniqueConstraint("tenant_id", "id", "device_id", name="uq_incidents_device_binding"),
        Index(
            "uq_incidents_active_group",
            "tenant_id",
            "device_id",
            "responder_ip",
            "responder_port",
            "transport",
            "bucket_at",
            unique=True,
            postgresql_where=text("evidence_expiry_id IS NULL"),
        ),
        UniqueConstraint("tenant_id", "id", "evidence_expiry_id", name="uq_incidents_expiry_group"),
        ForeignKeyConstraint(
            ["tenant_id", "id", "evidence_expiry_id"],
            [
                "positive_evidence_expiry_cases.tenant_id",
                "positive_evidence_expiry_cases.incident_id",
                "positive_evidence_expiry_cases.expiry_id",
            ],
            name="fk_incidents_expiry_case",
            use_alter=True,
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "device_id"],
            ["devices.tenant_id", "devices.id"],
            name="fk_incidents_device",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "assigned_user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_incidents_assignee",
            ondelete="RESTRICT",
        ),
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
            "severity_max = 'medium' AND last_seen_at >= first_seen_at", name="v1_severity_interval"
        ),
        CheckConstraint("alert_count >= 1", name="alert_count"),
        Index("ix_incidents_tenant_time", "tenant_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    device_id: Mapped[UUID]
    responder_ip: Mapped[IPv4Address | IPv6Address] = mapped_column(INET)
    responder_port: Mapped[int] = mapped_column(Integer)
    transport: Mapped[str] = mapped_column(String(7))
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


class IncidentAlert(Base):
    __tablename__ = "incident_alerts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "incident_id", "device_id"],
            ["network_incidents.tenant_id", "network_incidents.id", "network_incidents.device_id"],
            name="fk_incident_alerts_incident",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "alert_id", "device_id"],
            ["network_alerts.tenant_id", "network_alerts.id", "network_alerts.device_id"],
            name="fk_incident_alerts_alert",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "alert_id", name="uq_incident_alerts_alert"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    incident_id: Mapped[UUID] = mapped_column(primary_key=True)
    alert_id: Mapped[UUID] = mapped_column(primary_key=True)
    device_id: Mapped[UUID]
