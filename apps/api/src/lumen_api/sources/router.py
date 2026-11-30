from uuid import UUID

from fastapi import APIRouter, Request
from lumen_contracts.fixture_catalog import approved_fixtures
from lumen_contracts.pcap_catalog import approved_pcaps

from lumen_api.auth.router import ERROR_RESPONSES, request_id
from lumen_api.errors import ErrorEnvelope
from lumen_api.sensors.dependencies import AuthenticatedSensor
from lumen_api.sensors.models import CaptureMode
from lumen_api.sources.completion import complete_source, completion_detail
from lumen_api.sources.schemas import (
    CompletionView,
    PcapSourceRegister,
    QnxLabTapSourceRegister,
    RegistrationResult,
    SourceCatalog,
    SourceComplete,
    SourceRegister,
    SourceView,
)
from lumen_api.sources.service import owned_source, register_source

router = APIRouter(prefix="/api/v1/sensor", tags=["source sessions"], responses=ERROR_RESPONSES)


@router.get("/source-inputs", response_model=SourceCatalog)
def source_inputs(context: AuthenticatedSensor) -> SourceCatalog:
    replay = context.identity.sensor.capture_mode == CaptureMode.PCAP_REPLAY
    return SourceCatalog(inputs=approved_fixtures(), pcap_inputs=approved_pcaps() if replay else ())


@router.post(
    "/source-sessions", response_model=RegistrationResult, responses={410: {"model": ErrorEnvelope}}
)
def register(
    payload: SourceRegister | PcapSourceRegister | QnxLabTapSourceRegister,
    context: AuthenticatedSensor,
    request: Request,
) -> RegistrationResult:
    return register_source(
        context.session, context.identity, payload, context.received_at, request_id(request)
    )


@router.get(
    "/source-sessions/{source_id}",
    response_model=SourceView,
    responses={410: {"model": ErrorEnvelope}},
)
def detail(source_id: UUID, context: AuthenticatedSensor) -> SourceView:
    return SourceView.model_validate(owned_source(context.session, context.identity, source_id))


@router.post(
    "/source-sessions/{source_id}/complete",
    response_model=CompletionView,
    responses={410: {"model": ErrorEnvelope}},
)
def complete(
    source_id: UUID,
    payload: SourceComplete,
    context: AuthenticatedSensor,
    request: Request,
) -> CompletionView:
    return complete_source(
        context.session,
        context.identity,
        source_id,
        payload,
        context.received_at,
        request_id(request),
    )


@router.get(
    "/source-sessions/{source_id}/completion",
    response_model=CompletionView,
    responses={410: {"model": ErrorEnvelope}},
)
def completion(source_id: UUID, context: AuthenticatedSensor) -> CompletionView:
    return completion_detail(context.session, context.identity, source_id)
