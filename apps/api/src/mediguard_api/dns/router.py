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
from mediguard_api.dns import service
from mediguard_api.dns.schemas import (
    DnsAlertDetail,
    DnsAlertPage,
    DnsBatchReceipt,
    DnsIngestRequest,
    DnsObservationDetail,
    DnsObservationPage,
    DnsObservationQuery,
    DnsSensorPatch,
    DnsSettings,
    DnsSettingsPatch,
)
from mediguard_api.errors import ApiError
from mediguard_api.events.schemas import Cursor
from mediguard_api.sensors.dependencies import AuthenticatedSensor

ingest_router = APIRouter(
    prefix="/api/v1/ingest/zeek", tags=["dns enrichment"], responses=ERROR_RESPONSES
)
router = APIRouter(prefix="/api/v1", tags=["dns enrichment"], responses=ERROR_RESPONSES)


def unique_query(request: Request) -> None:
    names = [name for name, _ in request.query_params.multi_items()]
    if len(names) != len(set(names)):
        raise ApiError(422, "invalid_request", "Request could not be validated")


def no_query(request: Request) -> None:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")


@ingest_router.post("/dns", response_model=DnsBatchReceipt)
def ingest_dns(
    payload: DnsIngestRequest, context: AuthenticatedSensor, request: Request
) -> DnsBatchReceipt:
    # Tenant and sensor come from the credential; nothing in the body is authoritative.
    return service.accept_batch(
        context.session, context.identity, payload, context.received_at, request_id(request)
    )


@router.get("/events/dns", response_model=DnsObservationPage)
def dns_events(
    context: Analyst, request: Request, query: Annotated[DnsObservationQuery, Query()]
) -> DnsObservationPage:
    unique_query(request)
    metadata_read_budget(request, context)
    return service.observation_page(context, query)


@router.get("/events/dns/{observation_id}", response_model=DnsObservationDetail)
def dns_event_detail(
    observation_id: UUID, context: Analyst, request: Request
) -> DnsObservationDetail:
    no_query(request)
    metadata_read_budget(request, context)
    return service.observation_detail(context, observation_id)


@router.get("/dns/alerts", response_model=DnsAlertPage)
def dns_alerts(
    context: Analyst,
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    after: Annotated[Cursor | None, Query()] = None,
) -> DnsAlertPage:
    unique_query(request)
    investigation_read_budget(request, context)
    return service.alert_page(context, limit, after)


@router.get("/dns/alerts/{alert_id}", response_model=DnsAlertDetail)
def dns_alert_detail(alert_id: UUID, context: Analyst, request: Request) -> DnsAlertDetail:
    no_query(request)
    investigation_read_budget(request, context)
    return service.alert_detail(context, alert_id)


@router.get("/dns/settings", response_model=DnsSettings)
def dns_settings(context: Administrator, request: Request) -> DnsSettings:
    no_query(request)
    investigation_read_budget(request, context)
    return service.read_settings(context)


@router.patch("/dns/settings", response_model=DnsSettings)
def update_dns_settings(
    payload: DnsSettingsPatch, context: Administrator, request: Request
) -> DnsSettings:
    no_query(request)
    admin_mutation_budget(request, context)
    return service.update_settings(context, payload, request_id(request))


@router.patch("/dns/sensors/{sensor_id}", response_model=DnsSettings)
def update_dns_sensor(
    sensor_id: UUID, payload: DnsSensorPatch, context: Administrator, request: Request
) -> DnsSettings:
    no_query(request)
    admin_mutation_budget(request, context)
    return service.update_sensor(context, sensor_id, payload, request_id(request))
