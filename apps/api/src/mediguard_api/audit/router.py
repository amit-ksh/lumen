from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy.engine import Engine

from mediguard_api.audit import epoch_seals, epochs, reads
from mediguard_api.audit.epoch_schemas import (
    AuditEpochPreview,
    AuditEpochQuery,
    AuditEpochSealReceipt,
    AuditEpochSealRequest,
)
from mediguard_api.audit.schemas import (
    AnchorList,
    AuditEventView,
    AuditPage,
    AuditQuery,
    AuditVerification,
    VerificationQuery,
)
from mediguard_api.auth.dependencies import (
    Administrator,
    admin_mutation_budget,
    investigation_read_budget,
)
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.errors import ApiError

router = APIRouter(prefix="/api/v1", tags=["audit"], responses=ERROR_RESPONSES)


def budget(request: Request, context: Administrator) -> None:
    names = [name for name, _ in request.query_params.multi_items()]
    if len(names) != len(set(names)):
        raise ApiError(422, "invalid_request", "Request could not be validated")
    investigation_read_budget(request, context)


@router.get("/audit-events", response_model=AuditPage)
def audit_events(
    context: Administrator, request: Request, query: Annotated[AuditQuery, Query()]
) -> AuditPage:
    budget(request, context)
    return reads.page(context, query)


@router.get("/audit-events/{event_id}", response_model=AuditEventView)
def audit_event_detail(event_id: UUID, context: Administrator, request: Request) -> AuditEventView:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")
    budget(request, context)
    return reads.detail(context, event_id)


def verification_budget(request: Request, context: Administrator) -> None:
    budget(request, context)
    assert context.runtime.proofs is not None
    consume_budgets(
        cast(Engine, request.app.state.engine),
        context.runtime.proofs,
        [
            (f"audit-verify-user:{context.identity.scope.tenant_id}:{context.identity.user.id}", 6),
            (f"audit-verify-tenant:{context.identity.scope.tenant_id}", 30),
        ],
        context.runtime.clock(),
    )


@router.get("/audit/verify", response_model=AuditVerification)
def audit_verification(
    context: Administrator, request: Request, query: Annotated[VerificationQuery, Query()]
) -> AuditVerification:
    verification_budget(request, context)
    return reads.verification(context, query)


@router.get("/audit/anchors", response_model=AnchorList)
def audit_anchors(context: Administrator, request: Request) -> AnchorList:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")
    budget(request, context)
    return reads.anchors(context)


@router.get("/audit/epoch-preview", response_model=AuditEpochPreview)
def audit_epoch_preview(
    context: Administrator, request: Request, query: Annotated[AuditEpochQuery, Query()]
) -> AuditEpochPreview:
    verification_budget(request, context)
    return epochs.preview(context, query)


@router.post("/audit/epoch-seals", response_model=AuditEpochSealReceipt)
def approve_audit_epoch(
    context: Administrator, request: Request, payload: AuditEpochSealRequest
) -> AuditEpochSealReceipt:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")
    verification_budget(request, context)
    admin_mutation_budget(request, context)
    return epoch_seals.seal(context, payload, request_id(request))


@router.get("/audit/epoch-seals/{operation_id}", response_model=AuditEpochSealReceipt)
def audit_epoch_seal_receipt(
    operation_id: UUID, context: Administrator, request: Request
) -> AuditEpochSealReceipt:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")
    verification_budget(request, context)
    return epoch_seals.receipt(context, operation_id)
