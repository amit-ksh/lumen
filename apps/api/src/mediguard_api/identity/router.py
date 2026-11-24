from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from mediguard_api.auth.dependencies import (
    Administrator,
    Analyst,
    admin_mutation_budget,
    investigation_read_budget,
    metadata_read_budget,
)
from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.errors import ApiError
from mediguard_api.identity import service
from mediguard_api.identity.schemas import (
    BindingCreate,
    BindingPage,
    BindingPublish,
    BindingRevisionPage,
    BindingRevisionView,
    BindingView,
    IdentityBatchReceipt,
    IdentityIngestRequest,
    IdentityObservationDetail,
    IdentityObservationPage,
    IdentityObservationQuery,
    IdentitySensorPatch,
    IdentitySettings,
    IdentitySettingsPatch,
    ResolutionQuery,
    ResolutionView,
)
from mediguard_api.sensors.dependencies import AuthenticatedSensor

ingest_router = APIRouter(
    prefix="/api/v1/ingest/zeek", tags=["passive identity"], responses=ERROR_RESPONSES
)
router = APIRouter(prefix="/api/v1", tags=["passive identity"], responses=ERROR_RESPONSES)


def unique_query(request: Request) -> None:
    names = [name for name, _ in request.query_params.multi_items()]
    if len(names) != len(set(names)):
        raise ApiError(422, "invalid_request", "Request could not be validated")


def no_query(request: Request) -> None:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")


@ingest_router.post("/identity", response_model=IdentityBatchReceipt)
def ingest_identity(
    payload: IdentityIngestRequest, context: AuthenticatedSensor, request: Request
) -> IdentityBatchReceipt:
    # Tenant, sensor and segment come from the credential; nothing in the body is authoritative.
    return service.accept_batch(
        context.session, context.identity, payload, context.received_at, request_id(request)
    )


@router.get("/identity-observations", response_model=IdentityObservationPage)
def identity_observations(
    context: Analyst, request: Request, query: Annotated[IdentityObservationQuery, Query()]
) -> IdentityObservationPage:
    unique_query(request)
    metadata_read_budget(request, context)
    return service.observation_page(context, query)


@router.get("/identity-observations/{observation_id}", response_model=IdentityObservationDetail)
def identity_observation_detail(
    observation_id: UUID, context: Analyst, request: Request
) -> IdentityObservationDetail:
    no_query(request)
    metadata_read_budget(request, context)
    return service.observation_detail(context, observation_id)


@router.get("/identity/resolution", response_model=ResolutionView)
def identity_resolution(
    context: Analyst, request: Request, query: Annotated[ResolutionQuery, Query()]
) -> ResolutionView:
    unique_query(request)
    metadata_read_budget(request, context)
    return service.resolution(context, query.capture_segment_id, query.address, query.at)


@router.get("/identity/settings", response_model=IdentitySettings)
def identity_settings(context: Administrator, request: Request) -> IdentitySettings:
    no_query(request)
    investigation_read_budget(request, context)
    return service.read_settings(context)


@router.patch("/identity/settings", response_model=IdentitySettings)
def update_identity_settings(
    payload: IdentitySettingsPatch, context: Administrator, request: Request
) -> IdentitySettings:
    no_query(request)
    admin_mutation_budget(request, context)
    return service.update_settings(context, payload, request_id(request))


@router.patch("/identity/sensors/{sensor_id}", response_model=IdentitySettings)
def update_identity_sensor(
    sensor_id: UUID, payload: IdentitySensorPatch, context: Administrator, request: Request
) -> IdentitySettings:
    no_query(request)
    admin_mutation_budget(request, context)
    return service.update_sensor(context, sensor_id, payload, request_id(request))


@router.get("/device-bindings", response_model=BindingPage)
def device_bindings(
    context: Analyst,
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    after: UUID | None = None,
    device_id: UUID | None = None,
) -> BindingPage:
    unique_query(request)
    metadata_read_budget(request, context)
    return service.binding_page(context, limit, after, device_id)


@router.get("/device-bindings/{binding_id}", response_model=BindingView)
def device_binding_detail(binding_id: UUID, context: Analyst, request: Request) -> BindingView:
    no_query(request)
    metadata_read_budget(request, context)
    return BindingView.model_validate(
        service.find_binding(context.session, context.identity.scope, binding_id)
    )


@router.post("/device-bindings", response_model=BindingView, status_code=201)
def create_device_binding(
    payload: BindingCreate, context: Administrator, request: Request
) -> BindingView:
    no_query(request)
    admin_mutation_budget(request, context)
    return BindingView.model_validate(
        service.create_binding(
            context.session,
            context.identity.scope,
            context.identity.user.id,
            payload,
            context.runtime.clock(),
            request_id(request),
        )
    )


@router.get("/device-bindings/{binding_id}/revisions", response_model=BindingRevisionPage)
def device_binding_history(
    binding_id: UUID,
    context: Analyst,
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    after_version: int = Query(default=0, ge=0, le=2**31 - 1),
) -> BindingRevisionPage:
    unique_query(request)
    metadata_read_budget(request, context)
    return service.revision_page(context, binding_id, limit, after_version)


@router.post(
    "/device-bindings/{binding_id}/revisions", response_model=BindingRevisionView, status_code=201
)
def publish_device_binding(
    binding_id: UUID, payload: BindingPublish, context: Administrator, request: Request
) -> BindingRevisionView:
    no_query(request)
    admin_mutation_budget(request, context)
    return BindingRevisionView.model_validate(
        service.publish_binding(
            context.session,
            context.identity.scope,
            context.identity.user.id,
            binding_id,
            payload,
            context.runtime.clock(),
            request_id(request),
        )
    )
