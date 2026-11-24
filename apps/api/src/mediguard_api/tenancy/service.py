"""Tenant lifecycle and profile domain logic (F5; ADR-0051). Local lab only."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditHead
from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.models import BrowserSession
from mediguard_api.errors import ApiError
from mediguard_api.tenancy.models import LifecycleState, Tenant, TenantLifecycleEvent
from mediguard_api.tenancy.repository import TenantScope


def is_suspended(session: Session, scope: TenantScope) -> bool:
    state = session.scalar(select(Tenant.lifecycle_state).where(Tenant.id == scope.tenant_id))
    return state != LifecycleState.ACTIVE.value


def require_active(session: Session, scope: TenantScope) -> None:
    """Refuse suspended tenants. A missing tenant row also fails closed."""
    if is_suspended(session, scope):
        raise ApiError(403, "tenant_suspended", "This tenant is suspended")


def get_tenant(session: Session, scope: TenantScope) -> Tenant:
    tenant = session.scalar(select(Tenant).where(Tenant.id == scope.tenant_id))
    if tenant is None:
        raise ApiError(404, "not_found", "Resource not found")
    return tenant


def rename_tenant(
    session: Session, scope: TenantScope, actor: AuditActor, display_name: str, request_id: UUID
) -> Tenant:
    tenant = get_tenant(session, scope)
    if tenant.display_name != display_name:
        tenant.display_name = display_name
        session.flush()
        append_audit(
            session,
            scope,
            actor=actor,
            action="tenant.updated",
            resource_type="tenant",
            resource_id=tenant.id,
            request_id=request_id,
            metadata=AuditMetadata(fields_changed=("display_name",)),
        )
    return tenant


def record_event(
    session: Session,
    tenant_id: UUID,
    *,
    event_type: str,
    from_state: str | None,
    to_state: str,
    reason_code: str,
    now: datetime,
) -> TenantLifecycleEvent:
    event = TenantLifecycleEvent(
        tenant_id=tenant_id,
        event_type=event_type,
        from_state=from_state,
        to_state=to_state,
        reason_code=reason_code,
        occurred_at=now,
    )
    session.add(event)
    session.flush()
    return event


def _transition(
    session: Session,
    slug: str,
    *,
    target: LifecycleState,
    event_type: str,
    now: datetime,
    request_id: UUID,
) -> str:
    """Returns "changed" or "unchanged". Serialized with every request through the audit head."""
    tenant_id = session.scalar(select(Tenant.id).where(Tenant.slug == slug))
    if tenant_id is None:
        raise ApiError(404, "not_found", "Resource not found")
    # Full row lock: waits for in-flight authorization (key-share locks) and blocks new ones.
    session.scalar(
        select(AuditHead.tenant_id).where(AuditHead.tenant_id == tenant_id).with_for_update()
    )
    tenant = session.scalar(select(Tenant).where(Tenant.id == tenant_id).with_for_update())
    assert tenant is not None
    if tenant.lifecycle_state == target.value:
        return "unchanged"
    previous = tenant.lifecycle_state
    tenant.lifecycle_state = target.value
    session.flush()
    scope = TenantScope(tenant_id)
    if target is LifecycleState.SUSPENDED:
        session.execute(
            update(BrowserSession)
            .where(BrowserSession.tenant_id == tenant_id, BrowserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
    record_event(
        session,
        tenant_id,
        event_type=event_type,
        from_state=previous,
        to_state=target.value,
        reason_code="operator_request",
        now=now,
    )
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="system"),
        action="tenant.suspended" if target is LifecycleState.SUSPENDED else "tenant.resumed",
        resource_type="tenant",
        resource_id=tenant_id,
        request_id=request_id,
        metadata=AuditMetadata(reason_code="operator_request", fields_changed=("lifecycle_state",)),
    )
    return "changed"


def suspend_tenant(session: Session, slug: str, now: datetime, request_id: UUID) -> str:
    return _transition(
        session,
        slug,
        target=LifecycleState.SUSPENDED,
        event_type="suspended",
        now=now,
        request_id=request_id,
    )


def resume_tenant(session: Session, slug: str, now: datetime, request_id: UUID) -> str:
    return _transition(
        session,
        slug,
        target=LifecycleState.ACTIVE,
        event_type="resumed",
        now=now,
        request_id=request_id,
    )
