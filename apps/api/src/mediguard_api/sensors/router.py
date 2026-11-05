from typing import cast
from uuid import UUID

from fastapi import APIRouter, Query, Request

from mediguard_api.auth.dependencies import Administrator, Authenticated, admin_mutation_budget
from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.sensors import service
from mediguard_api.sensors.dependencies import AuthenticatedSensor, sensor_proofs
from mediguard_api.sensors.models import Sensor
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.sensors.schemas import (
    CredentialChange,
    HeartbeatAck,
    HeartbeatRequest,
    IssuedCredentialView,
    SensorCreate,
    SensorPage,
    SensorPatch,
    SensorView,
)

router = APIRouter(prefix="/api/v1", tags=["sensors"], responses=ERROR_RESPONSES)


def configured_proofs(request: Request) -> SensorProofs | None:
    return cast(SensorProofs | None, request.app.state.sensor_proofs)


@router.get("/sensors", response_model=SensorPage)
def sensors(
    context: Authenticated,
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    after: UUID | None = None,
) -> SensorPage:
    query = service.registry_query(context.identity.scope)
    if after is not None:
        query = query.where(Sensor.id > after)
    rows = list(context.session.execute(query.order_by(Sensor.id).limit(limit + 1)))
    return SensorPage(
        items=[
            service.project_sensor(*row, configured_proofs(request), context.runtime.clock())
            for row in rows[:limit]
        ],
        next_cursor=rows[limit - 1][0].id if len(rows) > limit else None,
    )


@router.get("/sensors/{sensor_id}", response_model=SensorView)
def sensor_detail(sensor_id: UUID, context: Authenticated, request: Request) -> SensorView:
    return service.view_sensor(
        context.session,
        context.identity.scope,
        sensor_id,
        configured_proofs(request),
        context.runtime.clock(),
    )


@router.post("/sensors", response_model=IssuedCredentialView, status_code=201)
def create_sensor(
    payload: SensorCreate, context: Administrator, request: Request
) -> IssuedCredentialView:
    admin_mutation_budget(request, context)
    proofs = sensor_proofs(request)
    issued = service.create_sensor(
        context.session,
        context.identity.scope,
        context.identity.user.id,
        payload,
        proofs,
        context.runtime.clock(),
        request_id(request),
    )
    return IssuedCredentialView(
        sensor=service.view_sensor(
            context.session,
            context.identity.scope,
            issued.sensor.id,
            proofs,
            context.runtime.clock(),
        ),
        token=issued.token,
    )


@router.patch("/sensors/{sensor_id}", response_model=SensorView)
def rename_sensor(
    sensor_id: UUID, payload: SensorPatch, context: Administrator, request: Request
) -> SensorView:
    admin_mutation_budget(request, context)
    service.rename_sensor(
        context.session,
        context.identity.scope,
        context.identity.user.id,
        sensor_id,
        payload,
        request_id(request),
    )
    context.session.flush()
    return service.view_sensor(
        context.session,
        context.identity.scope,
        sensor_id,
        configured_proofs(request),
        context.runtime.clock(),
    )


@router.post("/sensors/{sensor_id}/rotate-token", response_model=IssuedCredentialView)
def rotate_token(
    sensor_id: UUID, payload: CredentialChange, context: Administrator, request: Request
) -> IssuedCredentialView:
    admin_mutation_budget(request, context)
    proofs = sensor_proofs(request)
    issued = service.rotate_credential(
        context.session,
        context.identity.scope,
        context.identity.user.id,
        sensor_id,
        payload,
        proofs,
        context.runtime.clock(),
        request_id(request),
    )
    return IssuedCredentialView(
        sensor=service.view_sensor(
            context.session, context.identity.scope, sensor_id, proofs, context.runtime.clock()
        ),
        token=issued.token,
    )


@router.post("/sensors/{sensor_id}/revoke-token", response_model=SensorView)
def revoke_token(
    sensor_id: UUID, payload: CredentialChange, context: Administrator, request: Request
) -> SensorView:
    admin_mutation_budget(request, context)
    service.revoke_credential(
        context.session,
        context.identity.scope,
        context.identity.user.id,
        sensor_id,
        payload,
        context.runtime.clock(),
        request_id(request),
    )
    context.session.flush()
    return service.view_sensor(
        context.session,
        context.identity.scope,
        sensor_id,
        configured_proofs(request),
        context.runtime.clock(),
    )


@router.post("/sensor/heartbeat", response_model=HeartbeatAck)
def heartbeat(payload: HeartbeatRequest, context: AuthenticatedSensor) -> HeartbeatAck:
    return service.accept_heartbeat(context.session, context.identity, payload, context.received_at)
