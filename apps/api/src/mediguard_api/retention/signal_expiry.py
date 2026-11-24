"""Record and verify authorization to fence a whole signal-evidence component (ADR-0061)."""

import hmac
import json
from hashlib import sha256
from uuid import UUID

from sqlalchemy import and_, select, text, update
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
from mediguard_api.errors import ApiError
from mediguard_api.retention import signal_evidence
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.models import (
    PositiveEvidenceExpiry,
    PositiveEvidenceExpiryCase,
    PositiveEvidenceExpiryObservation,
)
from mediguard_api.retention.positive_expiry import (
    VerifiedPositiveExpiry,
    approval_audit,
    unavailable,
)
from mediguard_api.retention.schemas import PositiveEvidenceApproval, SignalEvidenceApprovalReceipt
from mediguard_api.signals.models import SignalAlert, SignalIncident

Fence = signal_evidence.Fence


def _audit_metadata(
    receipt: SignalEvidenceApprovalReceipt, alerts: list[UUID], fences: list[Fence]
) -> AuditMetadata:
    facts = receipt.model_dump()
    for field in ("age_basis_at", "eligible_at", "approved_at"):
        facts[field] = server_time(facts[field]).isoformat(timespec="microseconds")
    encoded = json.dumps(
        [
            "signal-evidence-approval-v1",
            facts,
            sorted(str(alert) for alert in alerts),
            sorted((kind, str(ref), str(owner)) for kind, ref, owner in fences),
        ],
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("ascii")
    return AuditMetadata(
        reason_code="retention_approved",
        positive_evidence_approval_sha256=sha256(encoded).hexdigest(),
    )


def verified_scope(
    session: Session, row: PositiveEvidenceExpiry, audit: AuditEvent | None
) -> VerifiedPositiveExpiry:
    try:
        result = SignalEvidenceApprovalReceipt.model_validate(row)
    except ValueError:
        raise unavailable() from None
    tenant, expiry_id = row.tenant_id, row.id
    cases = list(
        session.scalars(
            select(PositiveEvidenceExpiryCase.incident_id)
            .join(
                SignalIncident,
                and_(
                    SignalIncident.tenant_id == tenant,
                    SignalIncident.id == PositiveEvidenceExpiryCase.incident_id,
                ),
            )
            .where(
                PositiveEvidenceExpiryCase.tenant_id == tenant,
                PositiveEvidenceExpiryCase.expiry_id == expiry_id,
                PositiveEvidenceExpiryCase.kind == "signal",
                SignalIncident.evidence_expiry_id == expiry_id,
            )
            .limit(row.case_count + 1)
        )
    )
    alerts = list(
        session.scalars(
            select(SignalAlert.id)
            .where(
                SignalAlert.tenant_id == tenant,
                SignalAlert.evidence_expiry_id == expiry_id,
                SignalAlert.expired_incident_id == row.review_incident_id,
            )
            .order_by(SignalAlert.id)
            .limit(row.alert_count + 1)
        )
    )
    fence = PositiveEvidenceExpiryObservation
    fences: list[Fence] = [
        (kind, ref, owner)
        for kind, ref, owner in session.execute(
            select(fence.evidence_kind, fence.evidence_ref_id, fence.identity_observation_id)
            .where(fence.tenant_id == tenant, fence.expiry_id == expiry_id)
            .order_by(fence.evidence_kind, fence.evidence_ref_id)
            .limit(row.observation_count + 1)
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
        or cases != [row.review_incident_id]
        or len(alerts) != row.alert_count
        or len(fences) != row.observation_count
        or audit.details
        != _audit_metadata(result, alerts, fences).model_dump(exclude_none=True, mode="json")
    ):
        raise unavailable()
    assert row.review_incident_id is not None
    return VerifiedPositiveExpiry(
        result,
        (),
        (row.review_incident_id,),
        tuple(sorted((alert, row.review_incident_id) for alert in alerts)),
        kind="signal",
        family=row.review_family,
        fences=tuple(sorted(fences, key=lambda item: (item[0], str(item[1])))),
    )


def receipt(context: AuthContext, operation_id: UUID) -> SignalEvidenceApprovalReceipt:
    require_admin(context)
    session, tenant = context.session, context.identity.scope.tenant_id
    row = session.get(PositiveEvidenceExpiry, (tenant, operation_id))
    if row is None or row.review_kind != "signal":
        raise ApiError(404, "not_found", "Resource not found")
    result = verified_scope(session, row, approval_audit(session, tenant, operation_id)).receipt
    assert isinstance(result, SignalEvidenceApprovalReceipt)
    return result


def approve(
    context: AuthContext,
    incident_id: UUID,
    payload: PositiveEvidenceApproval,
    request_id: UUID,
) -> SignalEvidenceApprovalReceipt:
    require_admin(context)
    session, scope = context.session, context.identity.scope
    tenant, actor = scope.tenant_id, context.identity.user.id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    lock_tenant(session, scope, write=True)

    prior = session.get(PositiveEvidenceExpiry, (tenant, payload.operation_id))
    audit = approval_audit(session, tenant, payload.operation_id)
    if prior is not None:
        if (
            prior.review_kind != "signal"
            or prior.review_incident_id != incident_id
            or prior.approved_by != actor
            or prior.policy_version != payload.policy_version
            or not hmac.compare_digest(prior.component_sha256, payload.component_sha256)
        ):
            raise ApiError(409, "operation_conflict", "Expiry approval conflicts with prior intent")
        original = verified_scope(session, prior, audit).receipt
        assert isinstance(original, SignalEvidenceApprovalReceipt)
        return original
    if audit is not None:
        raise unavailable()

    now = server_time(context.runtime.clock())
    reviewed = signal_evidence.assess(session, scope, incident_id, now)
    timing, material = reviewed.view.timing, reviewed.material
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
            409, "positive_evidence_not_eligible", "Signal evidence is ineligible for expiry"
        )
    if not hmac.compare_digest(timing.component_sha256, payload.component_sha256):
        raise ApiError(409, "review_conflict", "The signal evidence review changed")

    alerts = [row.id for row in material.alerts]
    fences = list(material.fences)
    result = SignalEvidenceApprovalReceipt(
        tenant_id=tenant,
        id=payload.operation_id,
        review_incident_id=incident_id,
        review_family=reviewed.view.family,
        approved_by=actor,
        policy_version=timing.policy_version,
        retention_days=timing.retention_days,
        component_sha256=timing.component_sha256,
        age_basis_at=timing.age_basis_at,
        eligible_at=timing.eligible_at,
        approved_at=now,
        case_count=1,
        alert_count=len(alerts),
        observation_count=len(fences),
    )
    entry = append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action=POSITIVE_EXPIRY_ACTION,
        resource_type=POSITIVE_EXPIRY_RESOURCE,
        resource_id=result.id,
        request_id=request_id,
        metadata=_audit_metadata(result, alerts, fences),
    )
    run = PositiveEvidenceExpiry(
        **result.model_dump(exclude={"review_incident_id", "review_family"}),
        review_kind="signal",
        review_family=result.review_family,
        review_incident_id=incident_id,
        review_source_id=None,
        source_count=0,
        audit_id=entry.id,
    )
    session.add(run)
    session.flush()
    session.add(
        PositiveEvidenceExpiryCase(
            tenant_id=tenant, expiry_id=run.id, incident_id=incident_id, kind="signal"
        )
    )
    session.add_all(
        PositiveEvidenceExpiryObservation(
            tenant_id=tenant,
            expiry_id=run.id,
            evidence_kind=kind,
            evidence_ref_id=ref,
            identity_observation_id=owner,
        )
        for kind, ref, owner in fences
    )
    session.flush()

    closed_case = session.scalars(
        update(SignalIncident)
        .where(
            SignalIncident.tenant_id == tenant,
            SignalIncident.id == incident_id,
            SignalIncident.evidence_expiry_id.is_(None),
        )
        .values(evidence_expiry_id=run.id)
        .returning(SignalIncident.id)
    ).all()
    closed_alerts = session.scalars(
        update(SignalAlert)
        .where(
            SignalAlert.tenant_id == tenant,
            SignalAlert.id.in_(alerts),
            SignalAlert.evidence_expiry_id.is_(None),
        )
        .values(evidence_expiry_id=run.id, expired_incident_id=incident_id)
        .returning(SignalAlert.id)
    ).all()
    if closed_case != [incident_id] or set(closed_alerts) != set(alerts):
        raise unavailable()
    created = verified_scope(session, run, entry).receipt
    assert isinstance(created, SignalEvidenceApprovalReceipt)
    return created
