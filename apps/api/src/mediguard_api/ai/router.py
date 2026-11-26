from functools import partial
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.engine import Engine
from starlette.concurrency import run_in_threadpool

from mediguard_api.ai import assistant, service
from mediguard_api.ai.assistant import Analysis
from mediguard_api.ai.schemas import EvidenceBundle
from mediguard_api.ai.workflow import (
    Assistance,
    Prepared,
    finish_assistance,
    prepare_assistance,
    prepare_poll,
)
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


async def _deterministic(prepared: Prepared) -> Analysis:
    # The request path never calls a provider (ADR-0063); AI summaries come from the worker.
    return await assistant.assist(prepared.bundle.minimized_evidence)


@router.post(
    "/incidents/{incident_id}/assistance",
    response_model=Assistance,
    dependencies=[Depends(query_only)],
)
async def investigation_assistance(
    request: Request,
    prepared: Annotated[Prepared, Depends(prepare_assistance)],
) -> Assistance:
    try:
        analysis = await _deterministic(prepared)
        return await run_in_threadpool(finish_assistance, request, prepared, analysis)
    except ValueError:
        raise ApiError(503, "unavailable", "Investigation assistance is unavailable") from None


@router.get(
    "/incidents/{incident_id}/assistance",
    response_model=Assistance,
    dependencies=[Depends(query_only)],
)
async def investigation_assistance_state(
    request: Request,
    prepared: Annotated[Prepared, Depends(prepare_poll)],
) -> Assistance:
    """Poll only: re-prepares under the caller's authority and never enqueues."""
    try:
        analysis = await _deterministic(prepared)
        return await run_in_threadpool(
            partial(finish_assistance, enqueue_job=False), request, prepared, analysis
        )
    except ValueError:
        raise ApiError(503, "unavailable", "Investigation assistance is unavailable") from None
