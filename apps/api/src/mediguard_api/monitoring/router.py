from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from mediguard_api.auth.dependencies import Authenticated
from mediguard_api.auth.router import ERROR_RESPONSES
from mediguard_api.errors import ApiError
from mediguard_api.investigations.router import budget
from mediguard_api.monitoring import dashboard, peers
from mediguard_api.monitoring.schemas import MonitoringSummary, ObservedPeerPage, PeerQuery

router = APIRouter(prefix="/api/v1", tags=["selected monitoring"], responses=ERROR_RESPONSES)


@router.get("/dashboard/summary", response_model=MonitoringSummary)
def monitoring_summary(context: Authenticated, request: Request) -> MonitoringSummary:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")
    budget(request, context)
    return dashboard.summary(context)


@router.get("/devices/{device_id}/peers", response_model=ObservedPeerPage)
def observed_peers(
    device_id: UUID,
    context: Authenticated,
    request: Request,
    query: Annotated[PeerQuery, Query()],
) -> ObservedPeerPage:
    budget(request, context)
    return peers.page(context, device_id, query)
