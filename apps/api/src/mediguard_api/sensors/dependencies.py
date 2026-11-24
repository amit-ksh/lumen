import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from mediguard_api.auth.dependencies import session_factory
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.errors import ApiError
from mediguard_api.sensors.certificates import check_presented_certificate
from mediguard_api.sensors.mtls import SensorMtls
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.sensors.service import SensorIdentity, authenticate_sensor


def sensor_proofs(request: Request) -> SensorProofs:
    proofs = cast(SensorProofs | None, request.app.state.sensor_proofs)
    if proofs is None:
        raise ApiError(503, "unavailable", "Sensor authentication is unavailable")
    return proofs


def sensor_mtls(request: Request) -> SensorMtls:
    return cast(SensorMtls, getattr(request.app.state, "sensor_mtls", SensorMtls()))


@dataclass(frozen=True)
class SensorContext:
    session: Session
    identity: SensorIdentity
    received_at: datetime


def authenticated_sensor(request: Request) -> Iterator[SensorContext]:
    proofs = sensor_proofs(request)
    authorization = request.headers.get("authorization", "")
    match = re.fullmatch(r"(?i:Bearer) (mgs1\.[A-Za-z0-9_-]{150})", authorization)
    raw = match.group(1) if match else ""
    locator = proofs.locate(raw)
    if locator is None:
        raise ApiError(401, "sensor_unauthenticated", "Sensor authentication required")
    factory = session_factory(request)
    budget_time = request.app.state.auth.clock()
    peer = request.client.host if request.client else "unknown"
    operation = (
        "heartbeat"
        if request.url.path == "/api/v1/sensor/heartbeat"
        else "ingest"
        if request.url.path.startswith("/api/v1/ingest/")
        else "source"
    )
    consume_budgets(
        cast(Engine, request.app.state.engine),
        proofs,
        [
            (f"{operation}:sensor:{locator.tenant_id}:{locator.sensor_id}", 60),
            (f"{operation}:peer:{peer}", 600),
            (f"{operation}:global", 6000),
        ],
        budget_time,
    )
    with factory.begin() as session:
        identity = authenticate_sensor(session, proofs, locator, raw)
        # mTLS (ADR-0053): a proxy-verified certificate must match this bearer's sensor, and
        # "required" mode demands one. Unsigned or untrusted headers count as absent.
        mtls = sensor_mtls(request)
        now = request.app.state.auth.clock()
        fingerprint = mtls.verified_fingerprint(request, now)
        if fingerprint is not None:
            check_presented_certificate(session, identity, fingerprint, now)
        elif mtls.mode == "required":
            raise ApiError(401, "sensor_certificate_required", "Sensor certificate required")
        # Stamp serialized authenticated contact, not an untrusted sender/wire time.
        yield SensorContext(session, identity, request.app.state.auth.clock())


AuthenticatedSensor = Annotated[SensorContext, Depends(authenticated_sensor, scope="function")]
