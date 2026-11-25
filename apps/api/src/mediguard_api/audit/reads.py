"""Tenant-scoped projections and point-in-time local verification, without writes."""

from uuid import UUID

from pydantic import Field, ValidationError
from sqlalchemy import select, text

from mediguard_api import pagination
from mediguard_api.anchoring.models import AuditAnchor
from mediguard_api.anchoring.service import anchor_rows_status
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.schemas import (
    AnchorList,
    AnchorStatusView,
    AnchorView,
    AuditEventView,
    AuditPage,
    AuditQuery,
    AuditVerification,
    IncompleteAudit,
    InvalidAudit,
    Sequence,
    VerificationQuery,
    VerifiedAudit,
)
from mediguard_api.audit.service import (
    AUDIT_EPOCH_SEAL_ACTION,
    CONFIGURATION_APPROVAL_ACTION,
    CONFIGURATION_ERASURE_ACTION,
    DEVICE_ERASURE_ACTION,
    IDENTITY_APPROVAL_ACTION,
    INVESTIGATION_ERASURE_ACTION,
    POSITIVE_CHUNK_ACTION,
    POSITIVE_ERASURE_ACTION,
    POSITIVE_EXPIRY_ACTION,
    verify_chain,
)
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.errors import ApiError


class AuditPosition(pagination.CursorPosition):
    sequence: Sequence = Field(max_length=19)


def deadline(context: AuthContext) -> None:
    context.session.execute(text("SET LOCAL statement_timeout = '3s'"))
    context.session.execute(text("SET LOCAL lock_timeout = '1s'"))


def view(row: AuditEvent) -> AuditEventView:
    expected = {"outcome", "fields_changed", "reason_code"}
    if row.action == "export.prepared":
        expected.add("export")
    if row.action == INVESTIGATION_ERASURE_ACTION:
        expected.add("investigation_retirement_sha256")
    if row.action == POSITIVE_EXPIRY_ACTION:
        expected.add("positive_evidence_approval_sha256")
    if row.action in {POSITIVE_ERASURE_ACTION, POSITIVE_CHUNK_ACTION}:
        expected.add("positive_evidence_erasure_sha256")
    if row.action == CONFIGURATION_APPROVAL_ACTION:
        expected.add("configuration_approval_sha256")
    if row.action == CONFIGURATION_ERASURE_ACTION:
        expected.add("configuration_erasure_sha256")
    if row.action == IDENTITY_APPROVAL_ACTION:
        expected.add("identity_approval_sha256")
    if row.action == DEVICE_ERASURE_ACTION:
        expected.add("device_erasure_sha256")
    if row.action == AUDIT_EPOCH_SEAL_ACTION:
        expected.add("audit_epoch_seal_sha256")
    if set(row.details) != expected or (row.action == "export.prepared") != (
        row.resource_type == "metadata_export"
    ):
        raise ApiError(503, "audit_unavailable", "Audit record is unavailable")
    try:
        return AuditEventView.model_validate(
            {
                "id": row.id,
                "tenant_id": row.tenant_id,
                "sequence": str(row.sequence),
                "encoding_version": row.encoding_version,
                "actor_type": row.actor_type,
                "actor_id": row.user_actor_id,
                "action": row.action,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "occurred_at": row.occurred_at,
                "request_id": row.request_id,
                "metadata": row.details,
                "previous_hash": row.previous_hash,
                "entry_hash": row.entry_hash,
            }
        )
    except ValidationError:
        raise ApiError(503, "audit_unavailable", "Audit record is unavailable") from None


def page(context: AuthContext, query: AuditQuery) -> AuditPage:
    scope, proofs = context.identity.scope, context.runtime.proofs
    assert proofs is not None
    binding = pagination.binding(
        proofs,
        scope.tenant_id,
        context.identity.user.id,
        "audit-events-v1",
        query.canonical_filters(),
    )
    statement = select(AuditEvent).where(AuditEvent.tenant_id == scope.tenant_id)
    for name, attribute in (
        ("action", AuditEvent.action),
        ("resource_type", AuditEvent.resource_type),
        ("resource_id", AuditEvent.resource_id),
        ("actor_id", AuditEvent.user_actor_id),
    ):
        value = getattr(query, name)
        if value is not None:
            statement = statement.where(attribute == value)
    if query.after is not None:
        position = pagination.decode_payload(proofs, binding, query.after, AuditPosition)
        if not 1 <= int(position.sequence) <= 2**63 - 1:
            raise ApiError(422, "invalid_cursor", "Page cursor is invalid for this request")
        statement = statement.where(AuditEvent.sequence < int(position.sequence))
    deadline(context)
    rows = list(
        context.session.scalars(
            statement.order_by(AuditEvent.sequence.desc()).limit(query.limit + 1)
        )
    )
    cursor = None
    items = tuple(view(row) for row in rows[: query.limit])
    if len(rows) > query.limit:
        cursor = pagination.encode_payload(
            proofs, AuditPosition(binding=binding, sequence=items[-1].sequence)
        )
    return AuditPage(items=items, next_cursor=cursor)


def detail(context: AuthContext, identifier: UUID) -> AuditEventView:
    deadline(context)
    row = context.session.scalar(
        select(AuditEvent).where(
            AuditEvent.tenant_id == context.identity.scope.tenant_id, AuditEvent.id == identifier
        )
    )
    if row is None:
        raise ApiError(404, "audit_event_not_found", "Audit event not found")
    return view(row)


def verification(context: AuthContext, query: VerificationQuery) -> AuditVerification:
    deadline(context)
    scope = context.identity.scope
    result = verify_chain(context.session, scope, max_entries=query.max_entries)
    # verify_chain holds the shared head lock until the authorized transaction ends.
    head = context.session.scalar(select(AuditHead).where(AuditHead.tenant_id == scope.tenant_id))
    if head is None or result.failure_code == "missing_head":
        raise ApiError(503, "audit_unavailable", "Audit verification is unavailable")
    values = dict(
        tenant_id=scope.tenant_id,
        checked_at=context.runtime.clock(),
        checked_count=result.checked_count,
        max_entries=query.max_entries,
        head_sequence=str(head.last_sequence),
        head_hash=head.last_hash,
        anchor_status=AnchorStatusView.model_validate(
            anchor_rows_status(context.session, scope, head)
        ),
    )
    if result.valid:
        return VerifiedAudit.model_validate(values)
    if result.failure_code == "verification_limit":
        return IncompleteAudit.model_validate(values)
    return InvalidAudit.model_validate({**values, "failure_code": result.failure_code})


def anchors(context: AuthContext) -> AnchorList:
    deadline(context)
    scope = context.identity.scope
    head = context.session.scalar(select(AuditHead).where(AuditHead.tenant_id == scope.tenant_id))
    rows = context.session.scalars(
        select(AuditAnchor)
        .where(AuditAnchor.tenant_id == scope.tenant_id)
        .order_by(AuditAnchor.anchor_index.desc())
        .limit(50)
    )
    return AnchorList(
        status=AnchorStatusView.model_validate(anchor_rows_status(context.session, scope, head)),
        items=tuple(
            AnchorView(
                anchor_index=row.anchor_index,
                last_sequence=str(row.last_sequence),
                last_hash=row.last_hash,
                object_key=row.object_key,
                object_version=row.object_version,
                retain_until=row.retain_until,
                anchored_at=row.anchored_at,
                signature_key_id=row.signature_key_id,
            )
            for row in rows
        ),
    )
