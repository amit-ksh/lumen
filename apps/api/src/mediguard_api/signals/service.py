"""Write path for signal alerts: one alert and one automatic incident per subject bucket.

Every rule family calls `record_match` inside its own evaluation transaction. Alerts are
investigative signals; nothing here advises action on a device or changes human disposition.
"""

from dataclasses import dataclass
from datetime import datetime
from ipaddress import IPv4Address, IPv6Address
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from mediguard_api.audit.service import (
    AuditAction,
    AuditActor,
    AuditMetadata,
    ResourceType,
    append_audit,
)
from mediguard_api.investigations.registry import register
from mediguard_api.signals.models import (
    SignalAlert,
    SignalAlertEvidence,
    SignalIncident,
    SignalIncidentAlert,
)
from mediguard_api.tenancy.repository import TenantScope

SubjectKind = Literal["device", "segment_address"]
Address = IPv4Address | IPv6Address


@dataclass(frozen=True)
class Subject:
    kind: SubjectKind
    device_id: UUID | None = None
    capture_segment_id: UUID | None = None
    subject_ip: Address | None = None


@dataclass(frozen=True)
class Decision:
    """Deterministic rule outcome, already classified; text is fixed and carries no names."""

    family: str
    rule_id: str
    rule_version: int
    spec_sha256: str
    subject: Subject
    bucket_at: datetime
    severity: Literal["low", "medium"]
    evidence_confidence: Literal["high", "medium"]
    identity_confidence: Literal["high", "medium", "low", "unknown"]
    title: str
    description: str
    incident_title: str
    incident_summary: str


@dataclass(frozen=True)
class DnsObservationRef:
    observation_id: UUID
    device_id: UUID


@dataclass(frozen=True)
class IdentityEvaluationRef:
    """A matched ID-001 (device subject) or ID-002 (segment and address subject) evaluation."""

    evaluation_id: UUID
    device_id: UUID | None = None
    capture_segment_id: UUID | None = None
    subject_ip: Address | None = None


CONFIDENCE_ORDER = ("unknown", "low", "medium", "high")


def _subject_filter(
    model: type[SignalAlert] | type[SignalIncident], subject: Subject
) -> list[ColumnElement[bool]]:
    if subject.kind == "device":
        return [model.subject_kind == "device", model.device_id == subject.device_id]
    return [
        model.subject_kind == "segment_address",
        model.capture_segment_id == subject.capture_segment_id,
        model.subject_ip == subject.subject_ip,
    ]


def _system_audit(
    session: Session, scope: TenantScope, action: AuditAction, resource: ResourceType, rid: UUID
) -> None:
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="system"),
        action=action,
        resource_type=resource,
        resource_id=rid,
        request_id=uuid4(),
        metadata=AuditMetadata(reason_code="deterministic_rule"),
    )


def record_match(
    session: Session,
    scope: TenantScope,
    decision: Decision,
    evidence: DnsObservationRef | IdentityEvaluationRef,
    observed_at: datetime,
    now: datetime,
) -> SignalAlert:
    """Create or extend the alert and incident for this subject bucket and link the evidence."""
    tenant = scope.tenant_id
    subject = decision.subject
    alert = session.scalar(
        select(SignalAlert).where(
            SignalAlert.tenant_id == tenant,
            SignalAlert.rule_id == decision.rule_id,
            SignalAlert.rule_version == decision.rule_version,
            SignalAlert.bucket_at == decision.bucket_at,
            SignalAlert.evidence_expiry_id.is_(None),
            *_subject_filter(SignalAlert, subject),
        )
    )
    if alert is None:
        alert = SignalAlert(
            id=uuid4(),
            tenant_id=tenant,
            family=decision.family,
            rule_id=decision.rule_id,
            rule_version=decision.rule_version,
            spec_sha256=decision.spec_sha256,
            subject_kind=subject.kind,
            device_id=subject.device_id,
            capture_segment_id=subject.capture_segment_id,
            subject_ip=subject.subject_ip,
            bucket_at=decision.bucket_at,
            severity=decision.severity,
            evidence_confidence=decision.evidence_confidence,
            identity_confidence=decision.identity_confidence,
            title=decision.title,
            description=decision.description,
            match_count=1,
            first_seen_at=observed_at,
            last_seen_at=observed_at,
            created_at=now,
            updated_at=now,
        )
        session.add(alert)
        session.flush()
        _system_audit(session, scope, "alert.created", "signal_alert", alert.id)
    if isinstance(evidence, DnsObservationRef):
        row = SignalAlertEvidence(
            id=uuid4(),
            tenant_id=tenant,
            alert_id=alert.id,
            evidence_kind="dns_observation",
            dns_observation_id=evidence.observation_id,
            device_id=evidence.device_id,
            rule_id=decision.rule_id,
            rule_version=decision.rule_version,
            evaluation_outcome="matched",
        )
    else:
        row = SignalAlertEvidence(
            id=uuid4(),
            tenant_id=tenant,
            alert_id=alert.id,
            evidence_kind="identity_evaluation",
            identity_evaluation_id=evidence.evaluation_id,
            device_id=evidence.device_id,
            capture_segment_id=evidence.capture_segment_id,
            subject_ip=evidence.subject_ip,
            rule_id=decision.rule_id,
            rule_version=decision.rule_version,
            evaluation_outcome="matched",
        )
    session.add(row)
    session.flush()
    # The alert reports the weakest identity basis among its evidence, never an upgrade.
    if CONFIDENCE_ORDER.index(decision.identity_confidence) < CONFIDENCE_ORDER.index(
        alert.identity_confidence
    ):
        alert.identity_confidence = decision.identity_confidence
    alert.match_count = (
        session.scalar(
            select(func.count())
            .select_from(SignalAlertEvidence)
            .where(
                SignalAlertEvidence.tenant_id == tenant, SignalAlertEvidence.alert_id == alert.id
            )
        )
        or 0
    )
    alert.first_seen_at = min(alert.first_seen_at, observed_at)
    alert.last_seen_at = max(alert.last_seen_at, observed_at)
    alert.updated_at = now
    _system_audit(session, scope, "alert.evidence_added", "signal_alert", alert.id)
    _group(session, scope, decision, alert, observed_at, now)
    return alert


def _group(
    session: Session,
    scope: TenantScope,
    decision: Decision,
    alert: SignalAlert,
    observed_at: datetime,
    now: datetime,
) -> None:
    tenant = scope.tenant_id
    subject = decision.subject
    incident = session.scalar(
        select(SignalIncident).where(
            SignalIncident.tenant_id == tenant,
            SignalIncident.family == decision.family,
            SignalIncident.bucket_at == decision.bucket_at,
            SignalIncident.evidence_expiry_id.is_(None),
            *_subject_filter(SignalIncident, subject),
        )
    )
    if incident is None:
        incident = SignalIncident(
            id=uuid4(),
            tenant_id=tenant,
            family=decision.family,
            subject_kind=subject.kind,
            device_id=subject.device_id,
            capture_segment_id=subject.capture_segment_id,
            subject_ip=subject.subject_ip,
            bucket_at=decision.bucket_at,
            status="open",
            severity_max=decision.severity,
            title=decision.incident_title,
            summary=decision.incident_summary,
            alert_count=1,
            version=1,
            first_seen_at=observed_at,
            last_seen_at=observed_at,
            created_at=now,
            updated_at=now,
        )
        session.add(incident)
        session.flush()
        register(session, "signal", incident, now)
        _system_audit(session, scope, "incident.created", "signal_incident", incident.id)
    member = session.scalar(
        select(SignalIncidentAlert).where(
            SignalIncidentAlert.tenant_id == tenant,
            SignalIncidentAlert.incident_id == incident.id,
            SignalIncidentAlert.alert_id == alert.id,
        )
    )
    if member is None:
        session.add(
            SignalIncidentAlert(
                tenant_id=tenant,
                incident_id=incident.id,
                alert_id=alert.id,
                family=decision.family,
                device_id=subject.device_id,
            )
        )
        session.flush()
        _system_audit(session, scope, "incident.alert_linked", "signal_incident", incident.id)
    incident.alert_count = (
        session.scalar(
            select(func.count())
            .select_from(SignalIncidentAlert)
            .where(
                SignalIncidentAlert.tenant_id == tenant,
                SignalIncidentAlert.incident_id == incident.id,
            )
        )
        or 0
    )
    incident.severity_max = (
        "medium"
        if session.scalar(
            select(func.count())
            .select_from(SignalAlert)
            .join(
                SignalIncidentAlert,
                (SignalIncidentAlert.tenant_id == SignalAlert.tenant_id)
                & (SignalIncidentAlert.alert_id == SignalAlert.id),
            )
            .where(
                SignalIncidentAlert.tenant_id == tenant,
                SignalIncidentAlert.incident_id == incident.id,
                SignalAlert.severity == "medium",
            )
        )
        else "low"
    )
    incident.first_seen_at = min(incident.first_seen_at, observed_at)
    incident.last_seen_at = max(incident.last_seen_at, observed_at)
    incident.updated_at = now  # Human status, version, assignment and resolution are untouched.
