from typing import cast
from uuid import UUID

from fastapi import APIRouter, Request
from sqlalchemy.engine import Engine

from mediguard_api.auth.dependencies import Analyst
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.auth.router import ERROR_RESPONSES
from mediguard_api.errors import ApiError
from mediguard_api.exports import service
from mediguard_api.exports.schemas import ExportFile, ExportSelection

router = APIRouter(
    prefix="/api/v1/exports", tags=["selected metadata export"], responses=ERROR_RESPONSES
)


@router.post("", response_model=ExportFile)
def prepare_export(body: ExportSelection, context: Analyst, request: Request) -> ExportFile:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")
    assert context.runtime.proofs is not None
    scope = context.identity.scope
    consume_budgets(
        cast(Engine, request.app.state.engine),
        context.runtime.proofs,
        [
            (f"export-user:{scope.tenant_id}:{context.identity.user.id}", 10),
            (f"export-tenant:{scope.tenant_id}", 100),
        ],
        context.runtime.clock(),
    )
    return service.prepare(context, body, UUID(request.state.request_id))
