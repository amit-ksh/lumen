"""FK-backed human workflow; automatic detection groups retain their own tables."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


def owned_user(column: str, name: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", column], ["users.tenant_id", "users.id"], name=name, ondelete="RESTRICT"
    )


def handle_fk(name: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", "kind", "incident_id"],
        [
            "investigation_handles.tenant_id",
            "investigation_handles.kind",
            "investigation_handles.id",
        ],
        name=name,
        ondelete="RESTRICT",
    )


def receipt_fk(name: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", "actor_id", "operation_id", "kind", "incident_id", "action", "version"],
        [
            "investigation_receipts.tenant_id",
            "investigation_receipts.actor_id",
            "investigation_receipts.operation_id",
            "investigation_receipts.kind",
            "investigation_receipts.incident_id",
            "investigation_receipts.action",
            "investigation_receipts.resulting_version",
        ],
        name=name,
        ondelete="RESTRICT",
    )


class ManualIncident(Base):
    __tablename__ = "manual_incidents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_manual_incident_owned"),
        owned_user("assigned_user_id", "fk_manual_incident_assignee"),
        ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_manual_incident_tenant", ondelete="RESTRICT"
        ),
        CheckConstraint(
            "status IN ('open','under_review','resolved') AND version BETWEEN 1 AND 2147483647",
            name="lifecycle",
        ),
        CheckConstraint(
            "(status='resolved' AND resolved_at IS NOT NULL AND "
            "length(trim(resolution_reason)) BETWEEN 10 AND 500 AND "
            "resolution_reason IS NOT NULL) OR (status<>'resolved' AND "
            "resolved_at IS NULL AND resolution_reason IS NULL)",
            name="resolution",
        ),
        CheckConstraint(
            "alert_count BETWEEN 0 AND 1000 AND ((alert_count=0 AND severity_max IS NULL) "
            "OR (alert_count>0 AND severity_max IN ('low','medium') "
            "AND severity_max IS NOT NULL))",
            name="derived_severity",
        ),
        CheckConstraint(
            "length(trim(title)) BETWEEN 3 AND 120 AND length(trim(summary)) "
            "BETWEEN 10 AND 600 AND updated_at>=created_at",
            name="content_times",
        ),
        Index("ix_manual_incidents_time", "tenant_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    title: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(String(600))
    status: Mapped[str] = mapped_column(String(16))
    version: Mapped[int] = mapped_column(Integer)
    severity_max: Mapped[str | None] = mapped_column(String(8))
    alert_count: Mapped[int] = mapped_column(Integer)
    assigned_user_id: Mapped[UUID | None]
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InvestigationHandle(Base):
    __tablename__ = "investigation_handles"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "network_id"],
            ["network_incidents.tenant_id", "network_incidents.id"],
            name="fk_handle_network",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id"],
            ["sensor_gap_incidents.tenant_id", "sensor_gap_incidents.id"],
            name="fk_handle_sensor",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "manual_id"],
            ["manual_incidents.tenant_id", "manual_incidents.id"],
            name="fk_handle_manual",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "signal_id"],
            ["signal_incidents.tenant_id", "signal_incidents.id"],
            name="fk_handle_signal",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(kind='network' AND network_id=id AND network_id IS NOT NULL AND "
            "sensor_id IS NULL AND manual_id IS NULL AND signal_id IS NULL) OR "
            "(kind='sensor' AND sensor_id=id AND sensor_id IS NOT NULL AND network_id IS NULL "
            "AND manual_id IS NULL AND signal_id IS NULL) OR "
            "(kind='manual' AND manual_id=id AND manual_id IS NOT NULL AND network_id IS NULL "
            "AND sensor_id IS NULL AND signal_id IS NULL) OR "
            "(kind='signal' AND signal_id=id AND signal_id IS NOT NULL AND network_id IS NULL "
            "AND sensor_id IS NULL AND manual_id IS NULL)",
            name="typed_parent",
        ),
        CheckConstraint(
            "jsonb_typeof(initial_state)='object' AND octet_length(initial_state::text)<=4096",
            name="initial_bound",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    network_id: Mapped[UUID | None]
    sensor_id: Mapped[UUID | None]
    manual_id: Mapped[UUID | None]
    signal_id: Mapped[UUID | None]
    initial_state: Mapped[dict[str, object]] = mapped_column(JSONB)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InvestigationHoldRevision(Base):
    __tablename__ = "investigation_hold_revisions"
    __table_args__ = (
        handle_fk("fk_investigation_hold_parent"),
        owned_user("actor_id", "fk_investigation_hold_actor"),
        UniqueConstraint("tenant_id", "operation_id", name="uq_investigation_hold_operation"),
        CheckConstraint("version BETWEEN 1 AND 2147483647", name="version_range"),
        CheckConstraint(
            "investigation_version BETWEEN 1 AND 2147483647", name="investigation_version_range"
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), primary_key=True)
    incident_id: Mapped[UUID] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    investigation_version: Mapped[int]
    actor_id: Mapped[UUID]
    operation_id: Mapped[UUID]
    held: Mapped[bool]
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InvestigationRetirement(Base):
    __tablename__ = "investigation_retirements"
    __table_args__ = (
        handle_fk("fk_investigation_retirement_case"),
        owned_user("approved_by", "fk_investigation_retirement_actor"),
        UniqueConstraint("tenant_id", "operation_id", name="uq_investigation_retirement_operation"),
        ForeignKeyConstraint(
            ["tenant_id", "policy_version", "retention_days"],
            [
                "retention_policy_revisions.tenant_id",
                "retention_policy_revisions.version",
                "retention_policy_revisions.closed_investigation_days",
            ],
            name="fk_investigation_retirement_policy",
            ondelete="RESTRICT",
        ),
        CheckConstraint("investigation_version > 0 AND hold_version >= 0", name="review_versions"),
        CheckConstraint(
            "retention_days BETWEEN 1 AND 3650 "
            "AND age_basis_at <= retired_at - retention_days * INTERVAL '24 hours'",
            name="age",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), primary_key=True)
    incident_id: Mapped[UUID] = mapped_column(primary_key=True)
    operation_id: Mapped[UUID]
    policy_version: Mapped[int]
    retention_days: Mapped[int]
    approved_by: Mapped[UUID]
    investigation_version: Mapped[int]
    hold_version: Mapped[int]
    age_basis_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InvestigationReceipt(Base):
    __tablename__ = "investigation_receipts"
    __table_args__ = (
        Index("ix_investigation_receipts_case", "tenant_id", "kind", "incident_id"),
        CheckConstraint(
            "action NOT IN ('created','attached') OR kind='manual'", name="manual_actions"
        ),
        UniqueConstraint(
            "tenant_id",
            "actor_id",
            "operation_id",
            "kind",
            "incident_id",
            "action",
            "resulting_version",
            name="uq_receipt_result_binding",
        ),
        owned_user("actor_id", "fk_receipt_actor"),
        handle_fk("fk_receipt_parent"),
        CheckConstraint(
            "action IN ('created','attached','noted','status_changed','reopened','assigned') "
            "AND resulting_version BETWEEN 1 AND 2147483647",
            name="result",
        ),
        CheckConstraint("intent_digest ~ '^[a-f0-9]{64}$'", name="intent_digest"),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    actor_id: Mapped[UUID] = mapped_column(primary_key=True)
    operation_id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))
    incident_id: Mapped[UUID]
    action: Mapped[str] = mapped_column(String(16))
    intent_digest: Mapped[str] = mapped_column(String(64))
    resulting_version: Mapped[int] = mapped_column(Integer)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InvestigationHistory(Base):
    __tablename__ = "investigation_history"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_history_owned"),
        UniqueConstraint(
            "tenant_id",
            "id",
            "kind",
            "incident_id",
            "actor_id",
            "operation_id",
            "action",
            name="uq_history_note_binding",
        ),
        UniqueConstraint(
            "tenant_id", "id", "kind", "incident_id", "action", name="uq_history_link_binding"
        ),
        UniqueConstraint("tenant_id", "kind", "incident_id", "version", name="uq_history_version"),
        UniqueConstraint("tenant_id", "actor_id", "operation_id", name="uq_history_operation"),
        handle_fk("fk_history_parent"),
        receipt_fk("fk_history_receipt"),
        owned_user("actor_id", "fk_history_actor"),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "audit_id",
                "actor_id",
                "audit_resource_type",
                "incident_id",
                "audit_action",
            ],
            [
                "audit_events.tenant_id",
                "audit_events.id",
                "audit_events.user_actor_id",
                "audit_events.resource_type",
                "audit_events.resource_id",
                "audit_events.action",
            ],
            name="fk_history_audit",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "jsonb_typeof(after_state)='object' AND octet_length(after_state::text)<=4096 "
            "AND (before_state IS NULL OR (jsonb_typeof(before_state)='object' "
            "AND octet_length(before_state::text)<=4096))",
            name="state_bound",
        ),
        CheckConstraint(
            "length(trim(actor_name)) BETWEEN 1 AND 100 AND length(trim(rationale)) "
            "BETWEEN 10 AND 500 AND version BETWEEN 1 AND 2147483647",
            name="content",
        ),
        CheckConstraint(
            "action IN ('created','attached','noted','status_changed','reopened','assigned')",
            name="action",
        ),
        CheckConstraint(
            "audit_resource_type=kind||'_incident' AND audit_action=CASE action "
            "WHEN 'created' THEN 'incident.created' WHEN 'attached' THEN 'incident.alert_linked' "
            "WHEN 'noted' THEN 'incident.note_added' "
            "WHEN 'status_changed' THEN 'incident.status_changed' "
            "WHEN 'reopened' THEN 'incident.reopened' WHEN 'assigned' THEN 'incident.assigned' END",
            name="audit_binding",
        ),
        Index("ix_history_parent_time", "tenant_id", "kind", "incident_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(8))
    incident_id: Mapped[UUID]
    actor_id: Mapped[UUID]
    actor_name: Mapped[str] = mapped_column(String(100))
    operation_id: Mapped[UUID]
    version: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(16))
    rationale: Mapped[str] = mapped_column(String(500))
    before_state: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    after_state: Mapped[dict[str, object]] = mapped_column(JSONB)
    audit_id: Mapped[UUID]
    audit_resource_type: Mapped[str] = mapped_column(String(48))
    audit_action: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InvestigationNote(Base):
    __tablename__ = "investigation_notes"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_note_owned"),
        UniqueConstraint("tenant_id", "actor_id", "operation_id", name="uq_note_operation"),
        UniqueConstraint("tenant_id", "kind", "incident_id", "version", name="uq_note_version"),
        handle_fk("fk_note_parent"),
        receipt_fk("fk_note_receipt"),
        owned_user("actor_id", "fk_note_actor"),
        ForeignKeyConstraint(
            [
                "tenant_id",
                "history_id",
                "kind",
                "incident_id",
                "actor_id",
                "operation_id",
                "action",
            ],
            [
                "investigation_history.tenant_id",
                "investigation_history.id",
                "investigation_history.kind",
                "investigation_history.incident_id",
                "investigation_history.actor_id",
                "investigation_history.operation_id",
                "investigation_history.action",
            ],
            name="fk_note_history",
            ondelete="RESTRICT",
        ),
        CheckConstraint("action='noted'", name="note_action"),
        CheckConstraint("body_format IN ('plain_text', 'markdown')", name="body_format"),
        CheckConstraint(
            "length(trim(body)) BETWEEN 1 AND 4000 AND octet_length(body)<=16000 "
            "AND length(trim(actor_name)) BETWEEN 1 AND 100",
            name="content",
        ),
        Index("ix_notes_parent_version", "tenant_id", "kind", "incident_id", "version"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(8))
    incident_id: Mapped[UUID]
    actor_id: Mapped[UUID]
    actor_name: Mapped[str] = mapped_column(String(100))
    operation_id: Mapped[UUID]
    history_id: Mapped[UUID]
    version: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(16), default="noted")
    body: Mapped[str] = mapped_column(String(4000))
    body_format: Mapped[str] = mapped_column(
        String(16), default="plain_text", server_default="plain_text"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ManualIncidentAlert(Base):
    __tablename__ = "manual_incident_alerts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "history_id", name="uq_manual_alert_history"),
        UniqueConstraint("tenant_id", "case_id", "kind", "alert_id", name="uq_manual_alert"),
        Index("ix_manual_alert_reverse", "tenant_id", "kind", "alert_id", "case_id"),
        ForeignKeyConstraint(
            ["tenant_id", "case_id"],
            ["manual_incidents.tenant_id", "manual_incidents.id"],
            name="fk_manual_alert_case",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "network_id"],
            ["network_alerts.tenant_id", "network_alerts.id"],
            name="fk_manual_alert_network",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "sensor_id"],
            ["sensor_gap_alerts.tenant_id", "sensor_gap_alerts.id"],
            name="fk_manual_alert_sensor",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "signal_id"],
            ["signal_alerts.tenant_id", "signal_alerts.id"],
            name="fk_manual_alert_signal",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "history_id", "history_kind", "case_id", "history_action"],
            [
                "investigation_history.tenant_id",
                "investigation_history.id",
                "investigation_history.kind",
                "investigation_history.incident_id",
                "investigation_history.action",
            ],
            name="fk_manual_alert_history",
            ondelete="RESTRICT",
        ),
        CheckConstraint("history_kind='manual' AND history_action='attached'", name="history_type"),
        CheckConstraint(
            "(kind='network' AND network_id=alert_id AND network_id IS NOT NULL AND "
            "sensor_id IS NULL AND signal_id IS NULL) OR (kind='sensor' AND "
            "sensor_id=alert_id AND sensor_id IS NOT NULL AND network_id IS NULL AND "
            "signal_id IS NULL) OR (kind='signal' AND signal_id=alert_id AND "
            "signal_id IS NOT NULL AND network_id IS NULL AND sensor_id IS NULL)",
            name="typed_alert",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    case_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(8))
    alert_id: Mapped[UUID]
    network_id: Mapped[UUID | None]
    sensor_id: Mapped[UUID | None]
    signal_id: Mapped[UUID | None]
    history_id: Mapped[UUID]
    history_kind: Mapped[str] = mapped_column(String(8), default="manual")
    history_action: Mapped[str] = mapped_column(String(16), default="attached")
