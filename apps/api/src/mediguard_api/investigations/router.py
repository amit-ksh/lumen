from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Query, Request

from mediguard_api.auth.dependencies import Authenticated, investigation_read_budget
from mediguard_api.auth.router import ERROR_RESPONSES
from mediguard_api.errors import ApiError
from mediguard_api.investigations import related, service
from mediguard_api.investigations.schemas import (
    AlertPage,
    AlertView,
    EvidencePage,
    FailureSnapshotPage,
    IncidentPage,
    IncidentQuery,
    IncidentView,
    InvestigationQuery,
    TypedPageQuery,
    TypeQuery,
)
from mediguard_api.investigations.workflow_schemas import IncidentPageQuery, IncidentTypeQuery

router = APIRouter(prefix="/api/v1", tags=["investigation evidence"], responses=ERROR_RESPONSES)


def budget(request: Request, context: Authenticated) -> None:
    names = [name for name, _ in request.query_params.multi_items()]
    if len(names) != len(set(names)):
        raise ApiError(422, "invalid_request", "Request could not be validated")
    investigation_read_budget(request, context)


@router.get("/alerts", response_model=AlertPage)
def alerts(
    context: Authenticated, request: Request, query: Annotated[InvestigationQuery, Query()]
) -> AlertPage:
    budget(request, context)
    return cast(AlertPage, service.search(context, query, incidents=False))


@router.get("/alerts/{alert_id}", response_model=AlertView)
def alert_detail(
    alert_id: UUID, context: Authenticated, request: Request, query: Annotated[TypeQuery, Query()]
) -> AlertView:
    budget(request, context)
    return service.alert_detail(context, query.kind, alert_id)


@router.get("/alerts/{alert_id}/evidence", response_model=EvidencePage)
def alert_evidence(
    alert_id: UUID,
    context: Authenticated,
    request: Request,
    query: Annotated[TypedPageQuery, Query()],
) -> EvidencePage:
    budget(request, context)
    return service.evidence(context, alert_id, query)


@router.get("/alerts/{alert_id}/failure-snapshots", response_model=FailureSnapshotPage)
def failure_snapshots(
    alert_id: UUID,
    context: Authenticated,
    request: Request,
    query: Annotated[TypedPageQuery, Query()],
) -> FailureSnapshotPage:
    budget(request, context)
    return service.snapshots(context, alert_id, query)


@router.get("/incidents", response_model=IncidentPage)
def incidents(
    context: Authenticated, request: Request, query: Annotated[IncidentQuery, Query()]
) -> IncidentPage:
    budget(request, context)
    return cast(IncidentPage, service.search(context, query, incidents=True))


@router.get("/alerts/{alert_id}/incidents", response_model=IncidentPage)
def alert_incidents(
    alert_id: UUID,
    context: Authenticated,
    request: Request,
    query: Annotated[TypedPageQuery, Query()],
) -> IncidentPage:
    budget(request, context)
    return related.page(context, alert_id, query)


@router.get("/incidents/{incident_id}", response_model=IncidentView)
def incident_detail(
    incident_id: UUID,
    context: Authenticated,
    request: Request,
    query: Annotated[IncidentTypeQuery, Query()],
) -> IncidentView:
    budget(request, context)
    return service.incident_detail(context, query.kind, incident_id)


@router.get("/incidents/{incident_id}/alerts", response_model=AlertPage)
def incident_alerts(
    incident_id: UUID,
    context: Authenticated,
    request: Request,
    query: Annotated[IncidentPageQuery, Query()],
) -> AlertPage:
    budget(request, context)
    return service.members(context, incident_id, query)
