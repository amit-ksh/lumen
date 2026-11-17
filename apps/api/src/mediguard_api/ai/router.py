from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.engine import Engine

from mediguard_api.ai import service
from mediguard_api.ai.schemas import EvidenceBundle
from mediguard_api.auth.dependencies import Authenticated
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.auth.router import ERROR_RESPONSES
from mediguard_api.errors import ApiError
from mediguard_api.investigations.workflow_schemas import IncidentTypeQuery

router = APIRouter(prefix="/api/v1", tags=["local evidence preparation"], responses=ERROR_RESPONSES)


async def query_only(request: Request) -> None:
    names = [name for name, _ in request.query_params.multi_items()]
    if len(names) != len(set(names)) or await request.body():
        raise ApiError(422, "invalid_request", "Request could not be validated")


@router.get(
    "/incidents/{incident_id}/evidence-bundle",
    response_model=EvidenceBundle,
    dependencies=[Depends(query_only)],
)
def evidence_bundle(
    incident_id: UUID,
    context: Authenticated,
    request: Request,
    query: Annotated[IncidentTypeQuery, Query()],
) -> EvidenceBundle:
    assert context.runtime.proofs is not None
    scope = context.identity.scope
    consume_budgets(
        cast(Engine, request.app.state.engine),
        context.runtime.proofs,
        [
            (f"evidence-user:{scope.tenant_id}:{context.identity.user.id}", 10),
            (f"evidence-tenant:{scope.tenant_id}", 100),
        ],
        context.runtime.clock(),
    )
    return service.prepare(context, query.kind, incident_id)
