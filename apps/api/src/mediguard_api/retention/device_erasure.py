"""Atomically remove archived device display fields in an owned test runtime."""

from hmac import compare_digest
from typing import Literal
from uuid import UUID

from pydantic import ValidationError, field_validator
from sqlalchemy import text, update

from mediguard_api.ai.jobs import purge_tenant as purge_assistance
from mediguard_api.audit.service import (
    DEVICE_ERASURE_ACTION,
    DEVICE_ERASURE_RESOURCE,
    AuditActor,
    append_audit,
)
from mediguard_api.auth.dependencies import AuthContext, require_admin
from mediguard_api.auth.schemas import RequestContract
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.inventory.models import Device
from mediguard_api.inventory.schemas import DeviceView
from mediguard_api.inventory.service import find_device
from mediguard_api.retention.configuration import configuration_fingerprint
from mediguard_api.retention.device_erasure_receipt import (
    DeviceErasureReceipt,
    audit_metadata,
    find_audit,
    header_facts,
    unavailable,
    verified_erasure,
)
from mediguard_api.retention.eligibility import server_time
from mediguard_api.retention.identity_approval import Hash
from mediguard_api.retention.identity_erasure import DEVICE_CLEAR_FIELDS, prepare
from mediguard_api.retention.models import DeviceErasure


class DeviceErasureRequest(RequestContract):
    confirm_erasure: Literal[True]
    operation_id: UUID
    plan_sha256: Hash

    @field_validator("confirm_erasure", mode="before")
    @classmethod
    def explicit_erasure(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Device erasure requires explicit confirmation")
        return value


def receipt(context: AuthContext, operation_id: UUID) -> DeviceErasureReceipt:
    require_admin(context)
    session, tenant = context.session, context.identity.scope.tenant_id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    row = session.get(DeviceErasure, (tenant, operation_id))
    audit = find_audit(session, tenant, operation_id)
    if row is None:
        if audit is not None:
            raise unavailable()
        raise ApiError(404, "not_found", "Resource not found")
    return verified_erasure(session, row, audit)


def erase(
    context: AuthContext, approval_id: UUID, payload: DeviceErasureRequest, request_id: UUID
) -> DeviceErasureReceipt:
    require_admin(context)
    if context.runtime.settings.app_env != "test":
        raise ApiError(403, "device_erasure_disabled", "Device erasure is unavailable")
    session, scope = context.session, context.identity.scope
    tenant, actor = scope.tenant_id, context.identity.user.id
    session.execute(text("SET LOCAL transaction_timeout = '10s'"))
    lock_tenant(session, scope, write=True)

    previous = session.get(DeviceErasure, (tenant, payload.operation_id))
    audit = find_audit(session, tenant, payload.operation_id)
    if previous is not None:
        if (
            previous.approval_id != approval_id
            or previous.actor_id != actor
            or not compare_digest(previous.plan_sha256, payload.plan_sha256)
        ):
            raise ApiError(409, "operation_conflict", "Erasure conflicts with prior intent")
        return verified_erasure(session, previous, audit)
    if audit is not None:
        raise unavailable()

    now = server_time(context.runtime.clock())
    prepared, approved = prepare(context, approval_id, now)
    if not prepared.execution_available:
        raise ApiError(409, "identity_erasure_read_only", "The source identity is retained")
    if not compare_digest(prepared.plan_sha256, payload.plan_sha256):
        raise ApiError(
            409, "identity_erasure_review_changed", "The approved identity review changed"
        )
    original = find_device(session, scope, approved.identity_id)
    if (
        original.erasure_id is not None
        or original.archived_at is None
        or not original.created_at <= original.archived_at <= original.updated_at <= now
    ):
        raise unavailable()
    try:
        device_sha256 = configuration_fingerprint(DeviceView.model_validate(original).model_dump())
    except ValidationError:
        raise unavailable() from None
    result = DeviceErasureReceipt(
        id=payload.operation_id,
        tenant_id=tenant,
        approval_id=approved.id,
        device_id=original.id,
        device_version=original.version,
        archived_at=original.archived_at,
        actor_id=actor,
        erased_at=now,
        plan_sha256=prepared.plan_sha256,
    )
    audit = append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=actor),
        action=DEVICE_ERASURE_ACTION,
        resource_type=DEVICE_ERASURE_RESOURCE,
        resource_id=result.id,
        request_id=request_id,
        metadata=audit_metadata(result, approved, device_sha256, header_facts(original)),
    )
    row = DeviceErasure(
        id=result.id,
        tenant_id=tenant,
        approval_id=approved.id,
        device_id=original.id,
        actor_id=actor,
        audit_id=audit.id,
        erased_at=now,
        plan_sha256=result.plan_sha256,
        device_sha256=device_sha256,
    )
    session.add(row)
    session.flush()
    # Cached assistance may carry minimized facts about this identity (ADR-0063).
    purge_assistance(session, scope)
    fields = dict.fromkeys(DEVICE_CLEAR_FIELDS)
    changed = session.scalar(
        update(Device)
        .where(
            Device.tenant_id == tenant,
            Device.id == result.device_id,
            Device.version == result.device_version,
            Device.erasure_id.is_(None),
        )
        .values(**fields, erasure_id=result.id)
        .returning(Device.id)
    )
    if changed != result.device_id:
        raise unavailable()
    return verified_erasure(session, row, audit)
