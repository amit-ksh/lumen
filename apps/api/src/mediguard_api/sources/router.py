from uuid import UUID

from fastapi import APIRouter, Request
from mediguard_contracts.fixture_catalog import approved_fixtures

from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.sensors.dependencies import AuthenticatedSensor
from mediguard_api.sources.schemas import (
    RegistrationResult,
    SourceCatalog,
    SourceRegister,
    SourceView,
)
from mediguard_api.sources.service import owned_source, register_source

router = APIRouter(prefix="/api/v1/sensor", tags=["source sessions"], responses=ERROR_RESPONSES)


@router.get("/source-inputs", response_model=SourceCatalog)
def source_inputs(context: AuthenticatedSensor) -> SourceCatalog:
    return SourceCatalog(inputs=approved_fixtures())


@router.post("/source-sessions", response_model=RegistrationResult)
def register(
    payload: SourceRegister, context: AuthenticatedSensor, request: Request
) -> RegistrationResult:
    return register_source(
        context.session, context.identity, payload, context.received_at, request_id(request)
    )


@router.get("/source-sessions/{source_id}", response_model=SourceView)
def detail(source_id: UUID, context: AuthenticatedSensor) -> SourceView:
    return SourceView.model_validate(owned_source(context.session, context.identity, source_id))
