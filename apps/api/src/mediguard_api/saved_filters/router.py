from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy.engine import Engine

from mediguard_api.auth.dependencies import AuthContext, Authenticated, investigation_read_budget
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.errors import ApiError
from mediguard_api.saved_filters import service
from mediguard_api.saved_filters.schemas import (
    SavedFilterCreate,
    SavedFilterDelete,
    SavedFilterDeleted,
    SavedFilterList,
    SavedFilterPatch,
    SavedFilterQuery,
    SavedFilterView,
)
from mediguard_api.workspace.router import no_query

router = APIRouter(
    prefix="/api/v1/saved-filters", tags=["private saved filters"], responses=ERROR_RESPONSES
)


def write_budget(request: Request, context: AuthContext) -> None:
    no_query(request)
    assert context.runtime.proofs is not None
    scope = context.identity.scope
    consume_budgets(
        cast(Engine, request.app.state.engine),
        context.runtime.proofs,
        [
            (f"saved-filter-user:{scope.tenant_id}:{context.identity.user.id}", 30),
            (f"saved-filter-tenant:{scope.tenant_id}", 300),
        ],
        context.runtime.clock(),
    )


@router.get("", response_model=SavedFilterList)
def saved_filters(
    query: Annotated[SavedFilterQuery, Query()], context: Authenticated, request: Request
) -> SavedFilterList:
    if len(request.query_params.getlist("resource")) != 1:
        raise ApiError(422, "invalid_request", "Request could not be validated")
    investigation_read_budget(request, context)
    return service.page(context, query.resource)


@router.get("/{filter_id}", response_model=SavedFilterView)
def saved_filter(filter_id: UUID, context: Authenticated, request: Request) -> SavedFilterView:
    no_query(request)
    investigation_read_budget(request, context)
    return service.detail(context, filter_id)


@router.post("", response_model=SavedFilterView, status_code=201)
def create_saved_filter(
    payload: SavedFilterCreate, context: Authenticated, request: Request
) -> SavedFilterView:
    write_budget(request, context)
    return service.create(context, payload, request_id(request))


@router.patch("/{filter_id}", response_model=SavedFilterView)
def update_saved_filter(
    filter_id: UUID, payload: SavedFilterPatch, context: Authenticated, request: Request
) -> SavedFilterView:
    write_budget(request, context)
    return service.update(context, filter_id, payload, request_id(request))


@router.delete("/{filter_id}", response_model=SavedFilterDeleted)
def delete_saved_filter(
    filter_id: UUID, payload: SavedFilterDelete, context: Authenticated, request: Request
) -> SavedFilterDeleted:
    write_budget(request, context)
    return service.delete(context, filter_id, payload.version, request_id(request))
