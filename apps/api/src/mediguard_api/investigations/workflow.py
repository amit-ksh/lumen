"""Versioned, replay-safe human changes in the caller's authorization transaction."""

import hmac
import json
from typing import cast
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import func, select

from mediguard_api.audit.service import (
    AuditAction,
    AuditActor,
    AuditMetadata,
    ResourceType,
    append_audit,
)
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.auth.models import Role, User
from mediguard_api.detection.gap_models import SensorGapIncident
from mediguard_api.detection.models import NetworkIncident
from mediguard_api.errors import ApiError
from mediguard_api.investigations import service
from mediguard_api.investigations.models import (
    InvestigationHandle,
    InvestigationHistory,
    InvestigationNote,
    InvestigationReceipt,
    InvestigationRetirement,
    ManualIncident,
    ManualIncidentAlert,
)
from mediguard_api.investigations.registry import IncidentKind, register, state
from mediguard_api.investigations.retirement import active_case
from mediguard_api.investigations.workflow_schemas import (
    Action,
    AddNote,
    Assign,
    Attach,
    CreateManual,
    Disposition,
    HistoryView,
    Operation,
    ReceiptView,
    Reopen,
    SetStatus,
)
from mediguard_api.signals.models import SignalIncident

HumanIncident = NetworkIncident | SensorGapIncident | ManualIncident | SignalIncident


def check_chain(
    context: AuthContext, kind: IncidentKind, item: HumanIncident, handle: InvestigationHandle
) -> None:
    history = select(InvestigationHistory).where(
        InvestigationHistory.tenant_id == context.identity.scope.tenant_id,
        InvestigationHistory.kind == kind,
        InvestigationHistory.incident_id == item.id,
    )
    sub = history.subquery()
    count, minimum, maximum, noted, attached = context.session.execute(
        select(
            func.count(),
            func.min(sub.c.version),
            func.max(sub.c.version),
            func.count().filter(sub.c.action == "noted"),
            func.count().filter(sub.c.action == "attached"),
        ).select_from(sub)
    ).one()
    try:
        anchor = Disposition.model_validate(handle.initial_state)
        current = Disposition.model_validate(state(item))
        start = anchor.version if kind == "manual" else anchor.version + 1
        expected_count = item.version - start + 1
        if expected_count < 0 or count != expected_count:
            raise service.unavailable()
        if count:
            if minimum != start or maximum != item.version:
                raise service.unavailable()
            last = context.session.scalar(
                history.order_by(InvestigationHistory.version.desc()).limit(1)
            )
            assert last is not None
            previous_state = HistoryView.model_validate(last).after_state
        else:
            previous_state = anchor
        if current != previous_state:
            raise service.unavailable()
        notes = context.session.scalar(
            select(func.count())
            .select_from(InvestigationNote)
            .where(
                InvestigationNote.tenant_id == context.identity.scope.tenant_id,
                InvestigationNote.kind == kind,
                InvestigationNote.incident_id == item.id,
            )
        )
        if notes != noted:
            raise service.unavailable()
        if isinstance(item, ManualIncident):
            links = context.session.scalar(
                select(func.count())
                .select_from(ManualIncidentAlert)
                .where(
                    ManualIncidentAlert.tenant_id == context.identity.scope.tenant_id,
                    ManualIncidentAlert.case_id == item.id,
                )
            )
            if links != attached or links != item.alert_count:
                raise service.unavailable()
        elif attached:
            raise service.unavailable()
    except ValidationError:
        raise service.unavailable() from None


def owned(context: AuthContext, kind: IncidentKind, identifier: UUID) -> HumanIncident:
    models: dict[IncidentKind, type[HumanIncident]] = {
        "network": NetworkIncident,
        "sensor": SensorGapIncident,
        "manual": ManualIncident,
        "signal": SignalIncident,
    }
    model = models[kind]
    item = context.session.scalar(
        select(model)
        .where(
            model.tenant_id == context.identity.scope.tenant_id,
            model.id == identifier,
            active_case(model.tenant_id, kind, model.id),
        )
        .with_for_update()
    )
    if item is None:
        raise ApiError(404, "incident_not_found", "Incident not found")
    return cast(HumanIncident, item)


def checked_handle(
    context: AuthContext,
    kind: IncidentKind,
    item: HumanIncident,
) -> InvestigationHandle:
    handle = context.session.get(
        InvestigationHandle, (context.identity.scope.tenant_id, kind, item.id)
    )
    if handle is None:
        raise service.unavailable()
    check_chain(context, kind, item, handle)
    return handle


def digest(
    context: AuthContext,
    action: Action,
    kind: IncidentKind,
    identifier: UUID | None,
    payload: Operation,
) -> str:
    assert context.runtime.proofs is not None
    fields = payload.model_dump(mode="json")
    # Preserve the exact canonical encoding of previously recorded plain notes.
    if isinstance(payload, AddNote) and payload.body_format == "plain_text":
        fields.pop("body_format")
    data = json.dumps(
        [
            str(context.identity.scope.tenant_id),
            str(context.identity.user.id),
            action,
            kind,
            str(identifier) if identifier else None,
            fields,
        ],
        sort_keys=True,
        separators=(",", ":"),
    )
    return context.runtime.proofs.investigation_intent(data.encode())


def previous(context: AuthContext, payload: Operation, intent: str) -> ReceiptView | None:
    row = context.session.scalar(
        select(InvestigationReceipt).where(
            InvestigationReceipt.tenant_id == context.identity.scope.tenant_id,
            InvestigationReceipt.actor_id == context.identity.user.id,
            InvestigationReceipt.operation_id == payload.operation_id,
        )
    )
    if row is None:
        return None
    if context.session.get(InvestigationRetirement, (row.tenant_id, row.kind, row.incident_id)):
        raise ApiError(404, "incident_not_found", "Incident not found")
    if not hmac.compare_digest(row.intent_digest, intent):
        raise ApiError(409, "operation_conflict", "Operation conflicts with the recorded intent")
    return ReceiptView.model_validate(row)


def record(
    context: AuthContext,
    kind: IncidentKind,
    item: HumanIncident,
    action: Action,
    payload: Operation,
    intent: str,
    before: dict[str, object] | None,
    rationale: str,
    request_id: UUID,
) -> tuple[ReceiptView, UUID]:
    tenant, actor, now = (
        context.identity.scope.tenant_id,
        context.identity.user,
        context.runtime.clock(),
    )
    if now < item.updated_at:
        raise ApiError(409, "clock_conflict", "Server clock changed; retry after clock recovery")
    item.updated_at = now
    receipt = InvestigationReceipt(
        tenant_id=tenant,
        actor_id=actor.id,
        operation_id=payload.operation_id,
        kind=kind,
        incident_id=item.id,
        action=action,
        intent_digest=intent,
        resulting_version=item.version,
        recorded_at=now,
    )
    context.session.add(receipt)
    context.session.flush()
    audit_action = cast(
        AuditAction,
        {
            "created": "incident.created",
            "attached": "incident.alert_linked",
            "noted": "incident.note_added",
            "status_changed": "incident.status_changed",
            "reopened": "incident.reopened",
            "assigned": "incident.assigned",
        }[action],
    )
    resource_type = cast(ResourceType, kind + "_incident")
    audit = append_audit(
        context.session,
        context.identity.scope,
        actor=AuditActor(actor_type="user", user_id=actor.id),
        action=audit_action,
        resource_type=resource_type,
        resource_id=item.id,
        request_id=request_id,
        metadata=AuditMetadata(fields_changed=("version", action), reason_code="user_requested"),
    )
    history = InvestigationHistory(
        id=uuid4(),
        tenant_id=tenant,
        kind=kind,
        incident_id=item.id,
        actor_id=actor.id,
        actor_name=actor.display_name,
        operation_id=payload.operation_id,
        version=item.version,
        action=action,
        rationale=rationale,
        before_state=before,
        after_state=state(item),
        audit_id=audit.id,
        audit_resource_type=resource_type,
        audit_action=audit_action,
        created_at=now,
    )
    context.session.add(history)
    context.session.flush()
    return ReceiptView.model_validate(receipt), history.id


def create(context: AuthContext, payload: CreateManual, request_id: UUID) -> ReceiptView:
    service.deadline(context)
    intent = digest(context, "created", "manual", None, payload)
    prior = previous(context, payload, intent)
    if prior:
        return prior
    now = context.runtime.clock()
    item = ManualIncident(
        id=uuid4(),
        tenant_id=context.identity.scope.tenant_id,
        title=payload.title,
        summary=payload.summary,
        status="open",
        version=1,
        severity_max=None,
        alert_count=0,
        assigned_user_id=None,
        resolved_at=None,
        resolution_reason=None,
        created_at=now,
        updated_at=now,
    )
    context.session.add(item)
    context.session.flush()
    register(context.session, "manual", item, now)
    result, _ = record(
        context,
        "manual",
        item,
        "created",
        payload,
        intent,
        None,
        "Manual investigation created",
        request_id,
    )
    return result


def change(
    context: AuthContext,
    kind: IncidentKind,
    identifier: UUID,
    payload: AddNote | Attach | Assign | Reopen | SetStatus,
    request_id: UUID,
) -> ReceiptView:
    service.deadline(context)
    action: Action = (
        "noted"
        if isinstance(payload, AddNote)
        else "attached"
        if isinstance(payload, Attach)
        else "assigned"
        if isinstance(payload, Assign)
        else "reopened"
        if isinstance(payload, Reopen)
        else "status_changed"
    )
    item = owned(context, kind, identifier)
    intent = digest(context, action, kind, identifier, payload)
    prior = previous(context, payload, intent)
    if prior:
        return prior
    if item.version != payload.expected_version:
        raise ApiError(409, "version_conflict", "Investigation changed; refresh before retrying")
    if item.version >= 2**31 - 1:
        raise ApiError(409, "version_exhausted", "Investigation version is exhausted")
    checked_handle(context, kind, item)
    before = state(item)
    rationale = payload.rationale if hasattr(payload, "rationale") else "Human annotation added"
    alert = None
    if isinstance(payload, Assign):
        if item.assigned_user_id == payload.assigned_user_id:
            raise ApiError(409, "no_change", "Assignee is unchanged")
        if payload.assigned_user_id is not None:
            user = context.session.scalar(
                select(User).where(
                    User.tenant_id == item.tenant_id,
                    User.id == payload.assigned_user_id,
                    User.active.is_(True),
                    User.role.in_((Role.ADMIN, Role.ANALYST)),
                )
            )
            if user is None:
                raise ApiError(422, "invalid_assignee", "Assignee is unavailable")
        item.assigned_user_id = payload.assigned_user_id
    elif isinstance(payload, Reopen):
        if item.status != "resolved":
            raise ApiError(
                409, "invalid_transition", "Only a resolved investigation can be reopened"
            )
        item.status, item.resolved_at, item.resolution_reason = "open", None, None
    elif isinstance(payload, SetStatus):
        if item.status == "resolved" or item.status == payload.status:
            raise ApiError(409, "invalid_transition", "Status transition is unavailable")
        item.status = payload.status
        if payload.status == "resolved":
            item.resolved_at, item.resolution_reason = context.runtime.clock(), payload.rationale
    elif isinstance(payload, Attach):
        if not isinstance(item, ManualIncident):
            raise ApiError(409, "automatic_membership", "Attach alerts to a manual investigation")
        if item.alert_count >= 1000:
            raise ApiError(409, "attachment_limit", "Investigation attachment limit reached")
        alert = service.load_alert(context, payload.alert_kind, payload.alert_id)
        existing = context.session.scalar(
            select(ManualIncidentAlert.id).where(
                ManualIncidentAlert.tenant_id == item.tenant_id,
                ManualIncidentAlert.case_id == item.id,
                ManualIncidentAlert.kind == payload.alert_kind,
                ManualIncidentAlert.alert_id == payload.alert_id,
            )
        )
        if existing:
            raise ApiError(409, "already_attached", "Alert is already attached")
        item.alert_count += 1
        item.severity_max = (
            "medium" if alert.severity == "medium" or item.severity_max == "medium" else "low"
        )
    item.version += 1
    result, history_id = record(
        context, kind, item, action, payload, intent, before, rationale, request_id
    )
    if isinstance(payload, AddNote):
        context.session.add(
            InvestigationNote(
                tenant_id=item.tenant_id,
                kind=kind,
                incident_id=item.id,
                actor_id=context.identity.user.id,
                actor_name=context.identity.user.display_name,
                operation_id=payload.operation_id,
                history_id=history_id,
                version=item.version,
                body=payload.body,
                body_format=payload.body_format,
                created_at=result.recorded_at,
            )
        )
    elif isinstance(payload, Attach):
        context.session.add(
            ManualIncidentAlert(
                tenant_id=item.tenant_id,
                case_id=item.id,
                kind=payload.alert_kind,
                alert_id=payload.alert_id,
                network_id=payload.alert_id if payload.alert_kind == "network" else None,
                sensor_id=payload.alert_id if payload.alert_kind == "sensor" else None,
                signal_id=payload.alert_id if payload.alert_kind == "signal" else None,
                history_id=history_id,
            )
        )
    context.session.flush()
    return result
