from fastapi import APIRouter, Request

from mediguard_api.auth.dependencies import (
    Administrator,
    Authenticated,
    admin_mutation_budget,
    investigation_read_budget,
)
from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.errors import ApiError
from mediguard_api.workspace import service
from mediguard_api.workspace.schemas import WorkspaceContext, WorkspacePatch, WorkspaceResult

router = APIRouter(prefix="/api/v1", tags=["workspace context"], responses=ERROR_RESPONSES)


def no_query(request: Request) -> None:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")


@router.get("/workspace/context", response_model=WorkspaceContext)
def workspace_context(context: Authenticated, request: Request) -> WorkspaceContext:
    no_query(request)
    investigation_read_budget(request, context)
    return service.minimal_context(context)


@router.get("/settings", response_model=WorkspaceResult)
def workspace_settings(context: Administrator, request: Request) -> WorkspaceResult:
    no_query(request)
    investigation_read_budget(request, context)
    return service.read(context)


@router.patch("/settings", response_model=WorkspaceResult)
def update_workspace_settings(
    payload: WorkspacePatch,
    context: Administrator,
    request: Request,
) -> WorkspaceResult:
    no_query(request)
    admin_mutation_budget(request, context)
    return service.update(context, payload, request_id(request))
