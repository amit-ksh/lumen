"""Bounded dependency review for signal evidence (DNS-001 and ID-001/ID-002, ADR-0061).

A component is one signal incident, every alert grouped into it, the typed evidence behind those
alerts and the observation (DNS) or evaluation (identity) rows that evidence references. It is
eligible only when the incident is retired, no hold applies, no manual case is attached and the
family period has passed since the newest fact in the component.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    INVESTIGATION_ERASURE_ACTION,
    INVESTIGATION_ERASURE_RESOURCE,
    verify_chain,
)
from mediguard_api.dns.models import DnsObservation
from mediguard_api.errors import ApiError
from mediguard_api.identity.models import IdentityObservation, IdentityRuleEvaluation
from mediguard_api.investigations.models import (
    InvestigationHoldRevision,
    InvestigationRetirement,
    ManualIncidentAlert,
)
from mediguard_api.retention.eligibility import current_policy, server_time
from mediguard_api.retention.investigation_recovery import retirement_binding
from mediguard_api.retention.models import PositiveEvidenceExpiry
from mediguard_api.retention.recovery_record import RecoveryBlocked
from mediguard_api.retention.schemas import (
    POSITIVE_REVIEW_LIMIT,
    PositiveEvidenceTiming,
    PositiveTimingStatus,
    SignalEvidenceReview,
)
from mediguard_api.signals.models import (
    SignalAlert,
    SignalAlertEvidence,
    SignalIncident,
    SignalIncidentAlert,
)
from mediguard_api.tenancy.repository import TenantScope

DNS_KIND = "dns_observation"
IDENTITY_KIND = "identity_evaluation"
FAMILY_KIND = {"dns": DNS_KIND, "identity": IDENTITY_KIND}
# (evidence kind, evidence reference id, owning observation id for identity evaluations)
Fence = tuple[str, UUID, UUID | None]


def unavailable() -> ApiError:
    return ApiError(
        503, "retention_evidence_unavailable", "Signal evidence dependencies are unavailable"
    )


def _scope_limit() -> ApiError:
    return ApiError(
        503, "retention_evidence_scope_limit", "Signal evidence review scope is too large"
    )


@dataclass(frozen=True)
class SignalMaterial:
    """Everything a review binds, read under one tenant lock or recovery snapshot."""

    incident: SignalIncident
    alerts: tuple[SignalAlert, ...]
    fences: tuple[Fence, ...]
    lines: tuple[tuple[object, ...], ...]
    clocks: tuple[datetime, ...]


def _material(
    session: Session, tenant: UUID, incident_id: UUID, expiry_id: UUID | None
) -> SignalMaterial:
    """Read the exact component. `expiry_id` admits only that approval's own markers."""
    incident = session.scalar(
        select(SignalIncident).where(
            SignalIncident.tenant_id == tenant, SignalIncident.id == incident_id
        )
    )
    if incident is None:
        raise ApiError(404, "not_found", "Resource not found")
    if incident.evidence_expiry_id != expiry_id:
        if expiry_id is None:
            raise ApiError(
                409, "already_expired", "Signal evidence was already approved for expiry"
            )
        raise unavailable()
    kind = FAMILY_KIND.get(incident.family)
    if kind is None:
        raise unavailable()
    members = list(
        session.scalars(
            select(SignalIncidentAlert.alert_id)
            .where(
                SignalIncidentAlert.tenant_id == tenant,
                SignalIncidentAlert.incident_id == incident.id,
            )
            .order_by(SignalIncidentAlert.alert_id)
            .limit(POSITIVE_REVIEW_LIMIT + 1)
        )
    )
    if len(members) > POSITIVE_REVIEW_LIMIT:
        raise _scope_limit()
    alert = SignalAlert
    marker = (
        alert.evidence_expiry_id.is_(None)
        if expiry_id is None
        else and_(alert.evidence_expiry_id == expiry_id, alert.expired_incident_id == incident.id)
    )
    alerts = tuple(
        session.scalars(
            select(alert)
            .where(
                alert.tenant_id == tenant, alert.id.in_(members), alert.family == incident.family
            )
            .where(marker)
            .order_by(alert.id)
        )
    )
    if not members or [row.id for row in alerts] != members or incident.alert_count != len(members):
        raise unavailable()
    evidence = list(
        session.execute(
            select(
                SignalAlertEvidence.id,
                SignalAlertEvidence.alert_id,
                SignalAlertEvidence.evidence_kind,
                SignalAlertEvidence.dns_observation_id,
                SignalAlertEvidence.identity_evaluation_id,
                SignalAlertEvidence.device_id,
                SignalAlertEvidence.rule_id,
                SignalAlertEvidence.rule_version,
            )
            .where(
                SignalAlertEvidence.tenant_id == tenant, SignalAlertEvidence.alert_id.in_(members)
            )
            .order_by(SignalAlertEvidence.alert_id, SignalAlertEvidence.id)
            .limit(POSITIVE_REVIEW_LIMIT + 1)
        )
    )
    if len(evidence) > POSITIVE_REVIEW_LIMIT:
        raise _scope_limit()
    per_alert: dict[UUID, int] = {}
    for row in evidence:
        per_alert[row.alert_id] = per_alert.get(row.alert_id, 0) + 1
    if len(members) + len(evidence) + 1 > POSITIVE_REVIEW_LIMIT:
        raise _scope_limit()
    if (
        not evidence
        or any(row.evidence_kind != kind for row in evidence)
        or any(per_alert.get(row.id) != row.match_count for row in alerts)
    ):
        raise unavailable()

    lines: list[tuple[object, ...]] = [
        (
            "incident",
            incident.id,
            incident.family,
            incident.subject_kind,
            incident.device_id,
            incident.capture_segment_id,
            incident.subject_ip,
            incident.bucket_at,
            incident.alert_count,
            server_time(incident.updated_at),
        )
    ]
    clocks = [server_time(incident.updated_at)]
    for member in alerts:
        lines.append(
            (
                "alert",
                member.id,
                member.rule_id,
                member.rule_version,
                member.spec_sha256,
                member.severity,
                member.evidence_confidence,
                member.identity_confidence,
                member.match_count,
                server_time(member.first_seen_at),
                server_time(member.last_seen_at),
                server_time(member.updated_at),
            )
        )
        clocks.append(server_time(member.updated_at))

    fences: list[Fence] = []
    if kind == DNS_KIND:
        found = {
            row.id: row
            for row in session.execute(
                select(
                    DnsObservation.id,
                    DnsObservation.device_id,
                    DnsObservation.record_hash,
                    DnsObservation.fingerprint,
                    DnsObservation.rule_id,
                    DnsObservation.rule_version,
                    DnsObservation.eval_outcome,
                    DnsObservation.observed_at,
                    DnsObservation.received_at,
                ).where(
                    DnsObservation.tenant_id == tenant,
                    DnsObservation.id.in_([row.dns_observation_id for row in evidence]),
                )
            )
        }
        for row in evidence:
            observation = found.get(row.dns_observation_id)
            if (
                row.dns_observation_id is None
                or observation is None
                or observation.eval_outcome != "matched"
                or observation.device_id != row.device_id
            ):
                raise unavailable()
            fences.append((DNS_KIND, row.dns_observation_id, None))
            lines.append(
                (
                    "evidence",
                    row.id,
                    row.alert_id,
                    row.evidence_kind,
                    observation.id,
                    observation.record_hash,
                    observation.fingerprint,
                    observation.rule_id,
                    observation.rule_version,
                    server_time(observation.observed_at),
                    server_time(observation.received_at),
                )
            )
            clocks.append(server_time(observation.received_at))
    else:
        found_eval = {
            row.id: row
            for row in session.execute(
                select(
                    IdentityRuleEvaluation.id,
                    IdentityRuleEvaluation.observation_id,
                    IdentityRuleEvaluation.rule_id,
                    IdentityRuleEvaluation.rule_version,
                    IdentityRuleEvaluation.eval_outcome,
                    IdentityRuleEvaluation.eval_reason,
                    IdentityRuleEvaluation.evaluated_at,
                    IdentityObservation.record_hash,
                    IdentityObservation.received_at,
                )
                .join(
                    IdentityObservation,
                    and_(
                        IdentityObservation.tenant_id == tenant,
                        IdentityObservation.id == IdentityRuleEvaluation.observation_id,
                    ),
                )
                .where(
                    IdentityRuleEvaluation.tenant_id == tenant,
                    IdentityRuleEvaluation.id.in_([row.identity_evaluation_id for row in evidence]),
                )
            )
        }
        for row in evidence:
            evaluation = found_eval.get(row.identity_evaluation_id)
            if (
                row.identity_evaluation_id is None
                or evaluation is None
                or evaluation.eval_outcome != "matched"
                or evaluation.rule_id != row.rule_id
            ):
                raise unavailable()
            fences.append((IDENTITY_KIND, row.identity_evaluation_id, evaluation.observation_id))
            lines.append(
                (
                    "evidence",
                    row.id,
                    row.alert_id,
                    row.evidence_kind,
                    evaluation.id,
                    evaluation.observation_id,
                    evaluation.rule_id,
                    evaluation.rule_version,
                    evaluation.eval_reason,
                    evaluation.record_hash,
                    server_time(evaluation.evaluated_at),
                    server_time(evaluation.received_at),
                )
            )
            clocks.extend(
                (server_time(evaluation.evaluated_at), server_time(evaluation.received_at))
            )
    if len(set(fences)) != len(fences):
        raise unavailable()
    return SignalMaterial(incident, alerts, tuple(fences), tuple(lines), tuple(clocks))


def _retirement(
    session: Session, tenant: UUID, incident_id: UUID
) -> tuple[InvestigationRetirement, tuple[object, ...]] | None:
    marker = session.scalar(
        select(InvestigationRetirement).where(
            InvestigationRetirement.tenant_id == tenant,
            InvestigationRetirement.kind == "signal",
            InvestigationRetirement.incident_id == incident_id,
        )
    )
    if marker is None:
        return None
    audits = session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.resource_id == marker.operation_id,
            or_(
                AuditEvent.action == INVESTIGATION_ERASURE_ACTION,
                AuditEvent.resource_type == INVESTIGATION_ERASURE_RESOURCE,
            ),
        )
        .limit(2)
    ).all()
    if len(audits) != 1:
        raise unavailable()
    try:
        return marker, (
            "retirement",
            marker.incident_id,
            *retirement_binding(session, marker, audits[0]),
        )
    except RecoveryBlocked:
        raise unavailable() from None


def _digest(
    tenant: UUID,
    version: int,
    days: int,
    material: SignalMaterial,
    retirement: tuple[object, ...],
) -> str:
    digest = sha256()

    def add(fields: tuple[object, ...]) -> None:
        digest.update(json.dumps(fields, separators=(",", ":"), default=str).encode("ascii"))
        digest.update(b"\n")

    add(("signal-evidence-review-v1", tenant, version, days, material.incident.family))
    add(retirement)
    for line in material.lines:
        add(line)
    return digest.hexdigest()


@dataclass(frozen=True)
class ReviewedSignal:
    view: SignalEvidenceReview
    material: SignalMaterial


def policy_days(family: str, policy: object) -> int | None:
    column = "dns_observation_days" if family == "dns" else "passive_identity_days"
    value = getattr(policy, column, None) if policy is not None else None
    return value if isinstance(value, int) else None


def review(
    session: Session, scope: TenantScope, incident_id: UUID, now: datetime
) -> SignalEvidenceReview:
    return assess(session, scope, incident_id, now).view


def assess(
    session: Session, scope: TenantScope, incident_id: UUID, now: datetime
) -> ReviewedSignal:
    tenant = scope.tenant_id
    material = _material(session, tenant, incident_id, None)
    family = material.incident.family
    alert_ids = {row.id for row in material.alerts}
    manual = set(
        session.scalars(
            select(ManualIncidentAlert.case_id)
            .where(
                ManualIncidentAlert.tenant_id == tenant,
                ManualIncidentAlert.kind == "signal",
                ManualIncidentAlert.alert_id.in_(alert_ids),
            )
            .distinct()
            .limit(POSITIVE_REVIEW_LIMIT + 1)
        )
    )
    if len(material.alerts) + len(material.fences) + len(manual) + 1 > POSITIVE_REVIEW_LIMIT:
        raise _scope_limit()
    holds = InvestigationHoldRevision
    latest = session.execute(
        select(holds.kind, holds.held)
        .where(
            holds.tenant_id == tenant,
            or_(
                and_(holds.kind == "signal", holds.incident_id == incident_id),
                and_(holds.kind == "manual", holds.incident_id.in_(manual)),
            ),
        )
        .ext(distinct_on(holds.kind, holds.incident_id))
        .order_by(holds.kind, holds.incident_id, holds.version.desc())
    )
    held = list(latest)
    held_signal = sum(flag and kind == "signal" for kind, flag in held)
    held_manual = sum(flag and kind == "manual" for kind, flag in held)
    retired = _retirement(session, tenant, incident_id)
    unretired = 0 if retired is not None else 1
    now = server_time(now)
    policy = current_policy(session, scope)
    days = policy_days(family, policy)
    version = policy.version if policy is not None else 0
    if days is not None and policy is not None and server_time(policy.approved_at) > now:
        raise ApiError(503, "clock_not_ready", "Server clock is not ready")

    status: PositiveTimingStatus
    basis = deadline = digest = None
    if days is None:
        status = "policy_disabled"
    elif held_signal or held_manual:
        status = "held"
    elif unretired or manual:
        status = "investigation_pending"
    else:
        assert retired is not None
        if not verify_chain(session, scope).valid:
            raise unavailable()
        basis = max((server_time(retired[0].retired_at), *material.clocks))
        if basis > now:
            raise ApiError(503, "clock_not_ready", "Server clock is not ready")
        try:
            deadline = basis + timedelta(days=days)
        except OverflowError:
            raise ApiError(503, "clock_not_ready", "Server clock is not ready") from None
        digest = _digest(tenant, version, days, material, retired[1])
        status = "age_reached" if now >= deadline else "age_not_reached"
    view = SignalEvidenceReview(
        tenant_id=tenant,
        signal_incident_id=incident_id,
        family=family,  # type: ignore[arg-type]
        alert_count=len(material.alerts),
        observation_count=len(material.fences),
        unretired_count=unretired,
        attached_manual_count=len(manual),
        held_signal_count=held_signal,
        held_manual_count=held_manual,
        timing=PositiveEvidenceTiming(
            status=status,
            policy_version=version,
            retention_days=days,
            age_basis_at=basis,
            eligible_at=deadline,
            component_sha256=digest,
        ),
    )
    return ReviewedSignal(view, material)


def verify_retained_component(session: Session, approval: PositiveEvidenceExpiry) -> SignalMaterial:
    """Rebuild the review at the immutable approval clock; markers must be this approval's."""
    tenant = approval.tenant_id
    if approval.review_incident_id is None:
        raise unavailable()
    material = _material(session, tenant, approval.review_incident_id, approval.id)
    manual = select(ManualIncidentAlert.case_id).where(
        ManualIncidentAlert.tenant_id == tenant,
        ManualIncidentAlert.kind == "signal",
        ManualIncidentAlert.alert_id.in_([row.id for row in material.alerts]),
    )
    retired = _retirement(session, tenant, approval.review_incident_id)
    if retired is None or session.scalar(select(manual.exists())):
        raise unavailable()
    basis = max((server_time(retired[0].retired_at), *material.clocks))
    if (
        basis != server_time(approval.age_basis_at)
        or approval.review_family != material.incident.family
        or approval.alert_count != len(material.alerts)
        or approval.observation_count != len(material.fences)
        or _digest(tenant, approval.policy_version, approval.retention_days, material, retired[1])
        != approval.component_sha256
    ):
        raise unavailable()
    return material


def detector_digest(session: Session, tenant: UUID, incident_id: UUID, expiry_id: UUID) -> str:
    """Bind the preserved alert facts so erasure can prove they were not edited meanwhile."""
    alerts = session.execute(
        select(
            SignalAlert.id,
            SignalAlert.rule_id,
            SignalAlert.rule_version,
            SignalAlert.spec_sha256,
            SignalAlert.match_count,
            SignalAlert.severity,
            SignalAlert.evidence_confidence,
            SignalAlert.identity_confidence,
        )
        .where(
            SignalAlert.tenant_id == tenant,
            SignalAlert.evidence_expiry_id == expiry_id,
            SignalAlert.expired_incident_id == incident_id,
        )
        .order_by(SignalAlert.id)
        .limit(POSITIVE_REVIEW_LIMIT + 1)
    ).all()
    count = session.scalar(
        select(func.count())
        .select_from(SignalIncidentAlert)
        .where(
            SignalIncidentAlert.tenant_id == tenant, SignalIncidentAlert.incident_id == incident_id
        )
    )
    if not alerts or count != len(alerts):
        raise unavailable()
    encoded = json.dumps(
        ["signal-detector-v1", str(incident_id), [[str(item) for item in row] for row in alerts]],
        separators=(",", ":"),
    ).encode("ascii")
    return sha256(encoded).hexdigest()
