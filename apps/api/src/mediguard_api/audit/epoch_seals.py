"""Record an explicitly approved audit epoch on the isolated synthetic runtime."""

from hmac import compare_digest
from uuid import UUID, uuid4

from sqlalchemy import select, text

from mediguard_api.audit import epochs, reads
from mediguard_api.audit.epoch_models import AuditEpochSeal
from mediguard_api.audit.epoch_receipts import (
    audit_metadata,
    receipt_view,
    typed_events,
    verified_seal,
)
from mediguard_api.audit.epoch_schemas import (
    AuditEpochQuery,
    AuditEpochSealReceipt,
    AuditEpochSealRequest,
)
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.schemas import VerificationQuery
from mediguard_api.audit.service import (
    AUDIT_EPOCH_SEAL_ACTION,
    AUDIT_EPOCH_SEAL_RESOURCE,
    AuditActor,
    append_audit,
)
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.errors import ApiError
from mediguard_api.retention.recovery_record import RecoveryBlocked


def _unavailable() -> ApiError:
    return ApiError(503, "audit_unavailable", "Audit seal verification is unavailable")


def _verified_current_receipt(context: AuthContext) -> AuditEpochSealReceipt:
    verification = reads.verification(context, VerificationQuery())
    tenant = context.identity.scope.tenant_id
    head = context.session.get(AuditHead, tenant)
    if verification.status != "verified" or head is None:
        raise _unavailable()
    try:
        receipt = verified_seal(context.session, tenant, head)
    except RecoveryBlocked:
        raise _unavailable() from None
    if receipt is None:
        raise _unavailable()
    return receipt


def receipt(context: AuthContext, operation_id: UUID) -> AuditEpochSealReceipt:
    require_admin(context)
    session, tenant = context.session, context.identity.scope.tenant_id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    row = session.get(AuditEpochSeal, (tenant, operation_id))
    if (
        row is None
        and session.scalar(
            typed_events(tenant).where(AuditEvent.resource_id == operation_id).exists().select()
        )
        is not True
    ):
        raise ApiError(404, "not_found", "Resource not found")
    result = _verified_current_receipt(context)
    if result.id != operation_id:
        raise _unavailable()
    return result


def seal(
    context: AuthContext, payload: AuditEpochSealRequest, request_id: UUID
) -> AuditEpochSealReceipt:
    require_admin(context)
    if context.runtime.settings.app_env != "test":
        raise ApiError(403, "audit_epoch_seal_disabled", "Audit epoch sealing is unavailable")
    session, scope = context.session, context.identity.scope
    tenant, actor = scope.tenant_id, context.identity.user.id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    # The write authentication dependency already holds the tenant writer lock.
    existing = select(AuditEpochSeal.id).where(AuditEpochSeal.tenant_id == tenant)
    if session.scalar(select(existing.exists() | typed_events(tenant).exists())):
        recorded = _verified_current_receipt(context)
        if (
            recorded.id != payload.operation_id
            or recorded.actor_id != actor
            or recorded.retention_days != payload.retention_days
            or recorded.max_entries != payload.max_entries
            or not compare_digest(recorded.plan_sha256, payload.plan_sha256)
        ):
            raise ApiError(409, "operation_conflict", "An audit epoch is already sealed")
        return recorded

    proposed = epochs.preview(
        context,
        AuditEpochQuery(retention_days=payload.retention_days, max_entries=payload.max_entries),
    )
    if proposed.verification.status != "verified":
        raise _unavailable()
    prefix, plan = proposed.prefix, proposed.seal_plan_sha256
    if prefix is None or plan is None or not compare_digest(plan, payload.plan_sha256):
        raise ApiError(409, "audit_epoch_plan_changed", "The reviewed audit epoch changed")
    row = AuditEpochSeal(
        id=payload.operation_id,
        tenant_id=tenant,
        actor_id=actor,
        audit_id=uuid4(),
        format_version=1,
        retention_days=payload.retention_days,
        max_entries=payload.max_entries,
        checked_at=proposed.verification.checked_at,
        cutoff=proposed.cutoff,
        latest_occurred_at=prefix.latest_occurred_at,
        through_sequence=int(prefix.through_sequence),
        through_hash=prefix.through_hash,
        head_sequence=int(proposed.verification.head_sequence),
        head_hash=proposed.verification.head_hash,
        dependency_sha256=prefix.dependency_sha256,
        plan_sha256=plan,
    )
    result = receipt_view(row)
    event = append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action=AUDIT_EPOCH_SEAL_ACTION,
        resource_type=AUDIT_EPOCH_SEAL_RESOURCE,
        resource_id=row.id,
        request_id=request_id,
        metadata=audit_metadata(result),
        event_id=row.audit_id,
    )
    if event.sequence != row.head_sequence + 1 or event.previous_hash != row.head_hash:
        raise _unavailable()
    session.add(row)
    session.flush()
    return result
