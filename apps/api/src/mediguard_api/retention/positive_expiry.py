"""Record and verify authorization to fence a whole positive-evidence component."""

import hmac
import json
from dataclasses import dataclass
from hashlib import sha256
from typing import Literal
from uuid import UUID

from sqlalchemy import and_, or_, select, text, update
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import (
    POSITIVE_EXPIRY_ACTION,
    POSITIVE_EXPIRY_RESOURCE,
    AuditActor,
    AuditMetadata,
    append_audit,
    hash_entry,
)
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.detection.models import IncidentAlert, NetworkAlert, NetworkIncident
from mediguard_api.errors import ApiError
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.models import (
    PositiveEvidenceExpiry,
    PositiveEvidenceExpiryCase,
    PositiveEvidenceExpirySource,
)
from mediguard_api.retention.positive_evidence import assess, verify_retained_component
from mediguard_api.retention.schemas import (
    PositiveEvidenceApproval,
    PositiveEvidenceApprovalReceipt,
    SignalEvidenceApprovalReceipt,
)


def unavailable() -> ApiError:
    return ApiError(
        503, "retention_approval_unavailable", "Positive evidence approval is unavailable"
    )


def _audit_metadata(
    receipt: PositiveEvidenceApprovalReceipt,
    sources: list[tuple[UUID, UUID]],
    cases: list[UUID],
    alerts: list[tuple[UUID, UUID]],
) -> AuditMetadata:
    facts = receipt.model_dump()
    for field in ("age_basis_at", "eligible_at", "approved_at"):
        facts[field] = server_time(facts[field]).isoformat(timespec="microseconds")
    encoded = json.dumps(
        ["positive-evidence-approval-v1", facts, sorted(sources), sorted(cases), sorted(alerts)],
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("ascii")
    return AuditMetadata(
        reason_code="retention_approved",
        positive_evidence_approval_sha256=sha256(encoded).hexdigest(),
    )


def approval_audit(session: Session, tenant: UUID, operation_id: UUID) -> AuditEvent | None:
    found = session.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.resource_id == operation_id,
            or_(
                AuditEvent.action == POSITIVE_EXPIRY_ACTION,
                AuditEvent.resource_type == POSITIVE_EXPIRY_RESOURCE,
            ),
        )
        .limit(2)
    ).all()
    if len(found) > 1:
        raise unavailable()
    return found[0] if found else None


@dataclass(frozen=True)
class VerifiedPositiveExpiry:
    receipt: PositiveEvidenceApprovalReceipt | SignalEvidenceApprovalReceipt
    sources: tuple[tuple[UUID, UUID], ...]
    cases: tuple[UUID, ...]
    alerts: tuple[tuple[UUID, UUID], ...]
    # Signal approvals carry typed observation fences and no sources (ADR-0061).
    kind: Literal["network", "signal"] = "network"
    family: str | None = None
    fences: tuple[tuple[str, UUID, UUID | None], ...] = ()


def verified_scope(
    session: Session, row: PositiveEvidenceExpiry, audit: AuditEvent | None
) -> VerifiedPositiveExpiry:
    if row.review_kind == "signal":
        from mediguard_api.retention import signal_expiry

        return signal_expiry.verified_scope(session, row, audit)
    result = PositiveEvidenceApprovalReceipt.model_validate(row)
    tenant, expiry_id = row.tenant_id, row.id
    member, closed = PositiveEvidenceExpirySource, PositiveEvidenceExpiryCase
    sources = [
        (source, completion)
        for source, completion in session.execute(
            select(member.source_session_id, member.completion_id)
            .where(member.tenant_id == tenant, member.expiry_id == expiry_id)
            .limit(row.source_count + 1)
        )
    ]
    cases = list(
        session.scalars(
            select(closed.incident_id)
            .join(
                NetworkIncident,
                and_(NetworkIncident.tenant_id == tenant, NetworkIncident.id == closed.incident_id),
            )
            .where(
                closed.tenant_id == tenant,
                closed.expiry_id == expiry_id,
                NetworkIncident.evidence_expiry_id == expiry_id,
            )
            .limit(row.case_count + 1)
        )
    )
    active_case_link = IncidentAlert
    alerts = [
        (alert, case)
        for alert, case in session.execute(
            select(active_case_link.alert_id, active_case_link.incident_id)
            .join(
                NetworkAlert,
                and_(
                    NetworkAlert.tenant_id == tenant, NetworkAlert.id == active_case_link.alert_id
                ),
            )
            .where(
                active_case_link.tenant_id == tenant,
                active_case_link.incident_id.in_(cases),
                NetworkAlert.evidence_expiry_id == expiry_id,
                NetworkAlert.expired_incident_id == active_case_link.incident_id,
            )
            .limit(row.alert_count + 1)
        )
    ]
    if (
        audit is None
        or audit.id != row.audit_id
        or audit.tenant_id != tenant
        or audit.resource_id != expiry_id
        or audit.action != POSITIVE_EXPIRY_ACTION
        or audit.resource_type != POSITIVE_EXPIRY_RESOURCE
        or audit.actor_type != "user"
        or audit.user_actor_id != row.approved_by
        or audit.entry_hash != hash_entry(audit)
        or len(sources) != row.source_count
        or len(cases) != row.case_count
        or len(alerts) != row.alert_count
        or audit.details
        != _audit_metadata(result, sources, cases, alerts).model_dump(
            exclude_none=True, mode="json"
        )
    ):
        raise unavailable()
    return VerifiedPositiveExpiry(
        result, tuple(sorted(sources)), tuple(sorted(cases)), tuple(sorted(alerts))
    )


def verified_retained_scope(
    session: Session, row: PositiveEvidenceExpiry, audit: AuditEvent | None
) -> VerifiedPositiveExpiry:
    scope = verified_scope(session, row, audit)
    if scope.kind == "signal":
        from mediguard_api.retention import signal_evidence

        material = signal_evidence.verify_retained_component(session, row)
        if len(material.fences) != len(scope.fences) or set(material.fences) != set(scope.fences):
            raise unavailable()
        return scope
    verify_retained_component(
        session, row, scope.sources, set(scope.cases), {alert for alert, _ in scope.alerts}
    )
    return scope


def receipt(context: AuthContext, operation_id: UUID) -> PositiveEvidenceApprovalReceipt:
    require_admin(context)
    session, tenant = context.session, context.identity.scope.tenant_id
    row = session.get(PositiveEvidenceExpiry, (tenant, operation_id))
    if row is None or row.review_kind != "network":
        raise ApiError(404, "not_found", "Resource not found")
    receipt = verified_scope(session, row, approval_audit(session, tenant, operation_id)).receipt
    assert isinstance(receipt, PositiveEvidenceApprovalReceipt)
    return receipt


def approve(
    context: AuthContext, source_id: UUID, payload: PositiveEvidenceApproval, request_id: UUID
) -> PositiveEvidenceApprovalReceipt:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    tenant, actor = scope.tenant_id, context.identity.user.id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    lock_tenant(session, scope, write=True)

    prior = session.get(PositiveEvidenceExpiry, (tenant, payload.operation_id))
    audit = approval_audit(session, tenant, payload.operation_id)
    if prior is not None:
        if (
            prior.review_kind != "network"
            or prior.review_source_id != source_id
            or prior.approved_by != actor
            or prior.policy_version != payload.policy_version
            or not hmac.compare_digest(prior.component_sha256, payload.component_sha256)
        ):
            raise ApiError(409, "operation_conflict", "Expiry approval conflicts with prior intent")
        verified = verified_scope(session, prior, audit).receipt
        assert isinstance(verified, PositiveEvidenceApprovalReceipt)
        return verified
    if audit is not None:
        raise unavailable()

    now = server_time(context.runtime.clock())
    component = assess(session, scope, source_id, now, lock_work=True)
    reviewed = component.view
    timing = reviewed.timing
    if timing.policy_version != payload.policy_version:
        raise ApiError(409, "version_conflict", "The retention policy changed")
    if (
        timing.status != "age_reached"
        or timing.age_basis_at is None
        or timing.eligible_at is None
        or timing.retention_days is None
        or timing.component_sha256 is None
    ):
        raise ApiError(
            409, "positive_evidence_not_eligible", "Positive evidence is ineligible for expiry"
        )
    if not hmac.compare_digest(timing.component_sha256, payload.component_sha256):
        raise ApiError(409, "review_conflict", "The positive evidence review changed")

    links = IncidentAlert
    alerts = [
        (alert, case)
        for alert, case in session.execute(
            select(links.alert_id, links.incident_id)
            .where(links.tenant_id == tenant, links.incident_id.in_(component.cases))
            .limit(reviewed.alert_count + 1)
        )
    ]
    if {alert for alert, _ in alerts} != component.alerts or len(alerts) != reviewed.alert_count:
        raise unavailable()
    sources = list(component.source_completions)
    cases = sorted(component.cases)
    result = PositiveEvidenceApprovalReceipt(
        tenant_id=tenant,
        id=payload.operation_id,
        review_source_id=source_id,
        approved_by=actor,
        policy_version=timing.policy_version,
        retention_days=timing.retention_days,
        component_sha256=timing.component_sha256,
        age_basis_at=timing.age_basis_at,
        eligible_at=timing.eligible_at,
        approved_at=now,
        source_count=len(sources),
        case_count=len(cases),
        alert_count=len(alerts),
    )
    audit = append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action=POSITIVE_EXPIRY_ACTION,
        resource_type=POSITIVE_EXPIRY_RESOURCE,
        resource_id=result.id,
        request_id=request_id,
        metadata=_audit_metadata(result, sources, cases, alerts),
    )
    run = PositiveEvidenceExpiry(**result.model_dump(), audit_id=audit.id)
    session.add(run)
    session.flush()
    session.add_all(
        PositiveEvidenceExpirySource(
            tenant_id=tenant, expiry_id=run.id, source_session_id=source, completion_id=completion
        )
        for source, completion in sources
    )
    session.add_all(
        PositiveEvidenceExpiryCase(tenant_id=tenant, expiry_id=run.id, incident_id=case)
        for case in cases
    )
    session.flush()

    closed_cases = session.scalars(
        update(NetworkIncident)
        .where(
            NetworkIncident.tenant_id == tenant,
            NetworkIncident.id.in_(cases),
            NetworkIncident.evidence_expiry_id.is_(None),
        )
        .values(evidence_expiry_id=run.id)
        .returning(NetworkIncident.id)
    ).all()
    closed_alerts = session.scalars(
        update(NetworkAlert)
        .where(
            NetworkAlert.tenant_id == tenant,
            NetworkAlert.id.in_(component.alerts),
            NetworkAlert.evidence_expiry_id.is_(None),
            links.tenant_id == tenant,
            links.alert_id == NetworkAlert.id,
            links.incident_id.in_(cases),
        )
        .values(evidence_expiry_id=run.id, expired_incident_id=links.incident_id)
        .returning(NetworkAlert.id)
    ).all()
    if set(closed_cases) != component.cases or set(closed_alerts) != component.alerts:
        raise unavailable()
    created = verified_scope(session, run, audit).receipt
    assert isinstance(created, PositiveEvidenceApprovalReceipt)
    return created
