from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from mediguard_api.auth.dependencies import (
    Administrator,
    Analyst,
    Authenticated,
    admin_mutation_budget,
    investigation_write_budget,
)
from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.investigations import erasure, expiry, retention, workflow, workflow_reads
from mediguard_api.investigations.router import budget
from mediguard_api.investigations.schemas import PageQuery
from mediguard_api.investigations.workflow_schemas import (
    AddNote,
    Assign,
    AssigneesPage,
    AssignmentView,
    Attach,
    CreateManual,
    HistoryPage,
    IncidentPageQuery,
    IncidentTypeQuery,
    NotesPage,
    NotesQuery,
    ReceiptView,
    Reopen,
    SetStatus,
)

router = APIRouter(
    prefix="/api/v1", tags=["human investigation workflow"], responses=ERROR_RESPONSES
)


def write_budget(request: Request, context: Analyst) -> None:
    # Reuse duplicate-query rejection, then consume the separate write budget.
    budget(request, context)
    investigation_write_budget(request, context)


@router.post("/incidents", response_model=ReceiptView)
def create_incident(context: Analyst, request: Request, payload: CreateManual) -> ReceiptView:
    if request.query_params:
        from mediguard_api.errors import ApiError

        raise ApiError(422, "invalid_request", "Request could not be validated")
    write_budget(request, context)
    return workflow.create(context, payload, request_id(request))


@router.post("/incidents/{incident_id}/notes", response_model=ReceiptView)
def add_note(
    incident_id: UUID,
    context: Analyst,
    request: Request,
    payload: AddNote,
    query: Annotated[IncidentTypeQuery, Query()],
) -> ReceiptView:
    write_budget(request, context)
    return workflow.change(context, query.kind, incident_id, payload, request_id(request))


@router.post("/incidents/{incident_id}/alerts", response_model=ReceiptView)
def attach_alert(
    incident_id: UUID,
    context: Analyst,
    request: Request,
    payload: Attach,
    query: Annotated[IncidentTypeQuery, Query()],
) -> ReceiptView:
    write_budget(request, context)
    return workflow.change(context, query.kind, incident_id, payload, request_id(request))


@router.patch("/incidents/{incident_id}/status", response_model=ReceiptView)
def change_status(
    incident_id: UUID,
    context: Analyst,
    request: Request,
    payload: SetStatus,
    query: Annotated[IncidentTypeQuery, Query()],
) -> ReceiptView:
    write_budget(request, context)
    return workflow.change(context, query.kind, incident_id, payload, request_id(request))


@router.post("/incidents/{incident_id}/reopen", response_model=ReceiptView)
def reopen_incident(
    incident_id: UUID,
    context: Analyst,
    request: Request,
    payload: Reopen,
    query: Annotated[IncidentTypeQuery, Query()],
) -> ReceiptView:
    write_budget(request, context)
    return workflow.change(context, query.kind, incident_id, payload, request_id(request))


@router.patch("/incidents/{incident_id}/assignment", response_model=ReceiptView)
def assign_incident(
    incident_id: UUID,
    context: Analyst,
    request: Request,
    payload: Assign,
    query: Annotated[IncidentTypeQuery, Query()],
) -> ReceiptView:
    write_budget(request, context)
    return workflow.change(context, query.kind, incident_id, payload, request_id(request))


@router.get("/incidents/{incident_id}/assignment", response_model=AssignmentView)
def incident_assignment(
    incident_id: UUID,
    context: Authenticated,
    request: Request,
    query: Annotated[IncidentTypeQuery, Query()],
) -> AssignmentView:
    budget(request, context)
    return workflow_reads.assignment(context, query.kind, incident_id)


@router.get("/incidents/{incident_id}/notes", response_model=NotesPage)
def incident_notes(
    incident_id: UUID,
    context: Authenticated,
    request: Request,
    query: Annotated[NotesQuery, Query()],
) -> NotesPage:
    budget(request, context)
    return workflow_reads.notes(context, incident_id, query)


@router.get("/incidents/{incident_id}/history", response_model=HistoryPage)
def incident_history(
    incident_id: UUID,
    context: Authenticated,
    request: Request,
    query: Annotated[IncidentPageQuery, Query()],
) -> HistoryPage:
    budget(request, context)
    return workflow_reads.history(context, incident_id, query)


@router.get("/incidents/{incident_id}/retention-hold")
def investigation_hold(
    incident_id: UUID,
    context: Administrator,
    request: Request,
    query: Annotated[IncidentTypeQuery, Query()],
) -> retention.InvestigationHoldView:
    budget(request, context)
    return retention.hold_view(context, query.kind, incident_id)


@router.patch("/incidents/{incident_id}/retention-hold")
def change_investigation_hold(
    incident_id: UUID,
    context: Administrator,
    request: Request,
    payload: retention.InvestigationHoldRequest,
    query: Annotated[IncidentTypeQuery, Query()],
) -> retention.InvestigationHoldReceipt:
    budget(request, context)
    admin_mutation_budget(request, context)
    return retention.change_hold(context, query.kind, incident_id, payload, request_id(request))


@router.get("/incidents/{incident_id}/retention-hold/operations/{operation_id}")
def investigation_hold_receipt(
    incident_id: UUID,
    operation_id: UUID,
    context: Administrator,
    request: Request,
    query: Annotated[IncidentTypeQuery, Query()],
) -> retention.InvestigationHoldReceipt:
    budget(request, context)
    return retention.hold_receipt(context, query.kind, incident_id, operation_id)


@router.get("/incidents/{incident_id}/retention-expiry")
def investigation_expiry_review(
    incident_id: UUID,
    context: Administrator,
    request: Request,
    query: Annotated[IncidentTypeQuery, Query()],
) -> expiry.InvestigationExpiryReview:
    budget(request, context)
    return expiry.review(context, query.kind, incident_id)


@router.post("/incidents/{incident_id}/retention-expiry")
def retire_investigation(
    incident_id: UUID,
    context: Administrator,
    request: Request,
    payload: erasure.RetirementRequest,
    query: Annotated[IncidentTypeQuery, Query()],
) -> erasure.RetirementReceipt:
    budget(request, context)
    admin_mutation_budget(request, context)
    return erasure.retire(context, query.kind, incident_id, payload, request_id(request))


@router.get("/incidents/{incident_id}/retention-expiry/operations/{operation_id}")
def investigation_retirement_receipt(
    incident_id: UUID,
    operation_id: UUID,
    context: Administrator,
    request: Request,
    query: Annotated[IncidentTypeQuery, Query()],
) -> erasure.RetirementReceipt:
    budget(request, context)
    return erasure.retirement_receipt(context, query.kind, incident_id, operation_id)


@router.get("/investigation-assignees", response_model=AssigneesPage)
def investigation_assignees(
    context: Analyst, request: Request, query: Annotated[PageQuery, Query()]
) -> AssigneesPage:
    budget(request, context)
    return workflow_reads.assignees(context, query)
