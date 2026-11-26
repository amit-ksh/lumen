"""Configured API factory; authorization commits before HTTP success."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, SecretStr
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from starlette.exceptions import HTTPException

from mediguard_api.ai.enablement import build_provider
from mediguard_api.ai.jobs import Identity
from mediguard_api.ai.router import router as evidence_bundle_router
from mediguard_api.audit.router import router as audit_router
from mediguard_api.auth.dependencies import AuthRuntime
from mediguard_api.auth.passwords import Passwords
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.auth.router import auth_router, users_router
from mediguard_api.baselines.router import router as baselines_router
from mediguard_api.db import MIGRATION_HEAD, database_engine
from mediguard_api.dns.router import ingest_router as dns_ingest_router
from mediguard_api.dns.router import router as dns_router
from mediguard_api.errors import ApiError, error_response
from mediguard_api.events.router import router as events_router
from mediguard_api.exports.router import router as exports_router
from mediguard_api.http_boundary import ApiBoundary
from mediguard_api.identity.router import ingest_router as identity_ingest_router
from mediguard_api.identity.router import router as identity_router
from mediguard_api.imports.router import router as imports_router
from mediguard_api.ingestion.router import router as ingestion_router
from mediguard_api.inventory.router import router as inventory_router
from mediguard_api.investigations.router import router as investigations_router
from mediguard_api.investigations.workflow_router import router as workflow_router
from mediguard_api.mfa.router import router as mfa_router
from mediguard_api.mfa.vault import MfaVault
from mediguard_api.monitoring.router import router as monitoring_router
from mediguard_api.oidc.discovery import OidcRuntime
from mediguard_api.oidc.router import oidc_router, provider_router
from mediguard_api.openapi import mark_client_operations
from mediguard_api.retention.router import router as retention_router
from mediguard_api.saved_filters.router import router as saved_filters_router
from mediguard_api.secretstore import LabKvConfig, SecretResolver
from mediguard_api.sensors.mtls import SensorMtls
from mediguard_api.sensors.pki import IssuingCa, PkiError
from mediguard_api.sensors.proofs import SensorProofs
from mediguard_api.sensors.router import router as sensors_router
from mediguard_api.settings import Settings
from mediguard_api.sources.router import router as sources_router
from mediguard_api.tenancy.router import router as tenancy_router
from mediguard_api.workspace.router import router as workspace_router


class Health(BaseModel):
    status: Literal["ok", "not_ready"]
    stage: Literal["schema"] = "schema"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = app.state.auth.settings
    if app.state.owns_engine:
        app.state.engine = (
            database_engine(settings.database_url.get_secret_value())
            if settings.database_url
            else None
        )
    app.state.session_factory = sessionmaker(bind=app.state.engine, expire_on_commit=False)
    yield
    if app.state.owns_engine and app.state.engine is not None:
        app.state.engine.dispose()


health = APIRouter()


@health.get("/health/live", response_model=Health)
def live() -> Health:
    return Health(status="ok")


@health.get("/health/ready", response_model=Health, responses={503: {"model": Health}})
def ready(request: Request) -> Health | JSONResponse:
    engine = request.app.state.engine
    if engine is None:
        return JSONResponse(status_code=503, content=Health(status="not_ready").model_dump())
    try:
        with engine.connect() as connection:
            heads = list(
                connection.execute(text("SELECT version_num FROM alembic_version")).scalars()
            )
            if heads != [MIGRATION_HEAD]:
                return JSONResponse(
                    status_code=503, content=Health(status="not_ready").model_dump()
                )
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content=Health(status="not_ready").model_dump())
    return Health(status="ok")


def _previous(secret: SecretStr | None) -> str | None:
    return secret.get_secret_value() if secret else None


def _lab_ca(configuration: Settings) -> IssuingCa | None:
    """The optional lab issuing CA; any problem leaves issuance unavailable, never partial."""
    if not configuration.sensor_ca_chain_file or configuration.sensor_ca_key is None:
        return None
    try:
        path = Path(configuration.sensor_ca_chain_file)
        if not path.is_file() or path.stat().st_size > 32_768:
            return None
        return IssuingCa(
            path.read_bytes(), configuration.sensor_ca_key.get_secret_value().encode("utf-8")
        )
    except (OSError, PkiError):
        return None


def create_app(settings: Settings, *, engine: Engine | None = None) -> FastAPI:
    configuration = settings
    api = FastAPI(title="MediGuard API", version="0.0.0", lifespan=lifespan)
    api.state.engine = engine
    api.state.owns_engine = engine is None
    api.state.assist_provider = build_provider(configuration)
    api.state.assist_identity = (
        Identity(configuration.ai_provider, configuration.ai_model or "unspecified")
        if api.state.assist_provider is not None
        else None
    )
    api.state.sensor_proofs = (
        SensorProofs(
            configuration.sensor_token_pepper.get_secret_value(),
            _previous(configuration.sensor_token_pepper_previous),
            configuration.sensor_token_pepper_previous_until,
        )
        if configuration.sensor_token_pepper
        else None
    )
    api.state.sensor_mtls = SensorMtls(
        mode=configuration.sensor_mtls_mode,
        proxy_key=configuration.sensor_mtls_proxy_key.get_secret_value().encode("utf-8")
        if configuration.sensor_mtls_proxy_key
        else None,
        proxy_peer=configuration.sensor_mtls_proxy_peer,
        ca=_lab_ca(configuration),
    )
    api.state.auth = AuthRuntime(
        configuration,
        Passwords(),
        SessionProofs(
            configuration.session_secret.get_secret_value(),
            _previous(configuration.session_secret_previous),
            configuration.session_secret_previous_until,
        )
        if configuration.session_secret
        else None,
        mfa_vault=MfaVault(configuration.mfa_key.get_secret_value())
        if configuration.mfa_key
        else None,
    )
    api.state.oidc = OidcRuntime(
        SecretResolver(
            lab_kv=LabKvConfig(
                configuration.lab_kv_addr,
                configuration.lab_kv_token_ref or "",
                configuration.lab_kv_mount,
            )
            if configuration.lab_kv_addr
            else None,
            lab_allowed=configuration.app_env in {"development", "test"},
        )
    )
    api.add_middleware(ApiBoundary, settings=configuration)

    @api.exception_handler(ApiError)
    async def known_error(request: Request, error: ApiError) -> JSONResponse:
        response = error_response(request, error)
        if error.code == "sensor_unauthenticated":
            response.headers["WWW-Authenticate"] = "Bearer"
        if error.code == "unauthenticated":
            response.delete_cookie(
                api.state.auth.cookie_name,
                path="/",
                secure=configuration.session_cookie_secure,
                httponly=True,
                samesite="lax",
            )
        return response

    @api.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
        return error_response(
            request, ApiError(422, "invalid_request", "Request could not be validated")
        )

    @api.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, error: SQLAlchemyError) -> JSONResponse:
        if isinstance(error, IntegrityError):
            return error_response(
                request, ApiError(409, "resource_conflict", "Resource conflicts with existing data")
            )
        return error_response(request, ApiError(503, "unavailable", "Service is unavailable"))

    @api.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException) -> JSONResponse:
        return error_response(
            request, ApiError(error.status_code, "request_rejected", "Request rejected")
        )

    for router in (
        health,
        auth_router,
        mfa_router,
        oidc_router,
        provider_router,
        users_router,
        inventory_router,
        sensors_router,
        baselines_router,
        sources_router,
        ingestion_router,
        dns_ingest_router,
        identity_ingest_router,
        # Before events: the literal /events/dns must win over /events/{event_id}.
        dns_router,
        identity_router,
        imports_router,
        events_router,
        exports_router,
        saved_filters_router,
        investigations_router,
        evidence_bundle_router,
        workflow_router,
        monitoring_router,
        audit_router,
        workspace_router,
        tenancy_router,
        retention_router,
    ):
        mark_client_operations(router)
        api.include_router(router)
    return api
