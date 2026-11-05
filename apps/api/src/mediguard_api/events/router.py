from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from mediguard_api.auth.dependencies import Analyst, metadata_read_budget
from mediguard_api.auth.router import ERROR_RESPONSES
from mediguard_api.errors import ApiError
from mediguard_api.events import service
from mediguard_api.events.schemas import EventDetail, EventPage, EventQuery

router = APIRouter(prefix="/api/v1/events", tags=["normalized metadata"], responses=ERROR_RESPONSES)


@router.get("", response_model=EventPage)
def events(context: Analyst, request: Request, query: Annotated[EventQuery, Query()]) -> EventPage:
    names = [name for name, _ in request.query_params.multi_items()]
    if len(names) != len(set(names)):
        raise ApiError(422, "invalid_request", "Request could not be validated")
    metadata_read_budget(request, context)
    return service.page(context, query)


@router.get("/{event_id}", response_model=EventDetail)
def event_detail(event_id: UUID, context: Analyst, request: Request) -> EventDetail:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")
    metadata_read_budget(request, context)
    return service.detail(context, event_id)
