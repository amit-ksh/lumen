"""OIDC lab routes and provider administration (ADR-0052)."""

from typing import cast
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from mediguard_api.audit.service import AuditActor
from mediguard_api.auth.dependencies import (
    Administrator,
    AuthRuntime,
    admin_mutation_budget,
    require_origin,
    security,
    session_factory,
)
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.auth.router import ERROR_RESPONSES, _cookie, request_id
from mediguard_api.auth.schemas import OperationResult
from mediguard_api.auth.session_service import IssuedSession
from mediguard_api.oidc import service
from mediguard_api.oidc.discovery import OidcRuntime
from mediguard_api.oidc.models import TenantOidcProvider, UserExternalIdentity
from mediguard_api.oidc.schemas import (
    IdentityCreate,
    IdentityPage,
    IdentityView,
    OidcStart,
    OidcStartView,
    ProviderCreate,
    ProviderPage,
    ProviderPatch,
    ProviderView,
    PublicProvider,
    PublicProviders,
)

oidc_router = APIRouter(prefix="/api/v1/auth/oidc", tags=["auth"], responses=ERROR_RESPONSES)
provider_router = APIRouter(
    prefix="/api/v1/oidc-providers", tags=["oidc-providers"], responses=ERROR_RESPONSES
)
BINDING_TTL = 600


def _binding_name(runtime: AuthRuntime) -> str:
    return "__Host-mediguard_oidc" if runtime.settings.session_cookie_secure else "mediguard_oidc"


def _oidc(request: Request) -> OidcRuntime:
    return cast(OidcRuntime, request.app.state.oidc)


def _pre_session_budget(request: Request, runtime: AuthRuntime, label: str) -> None:
    assert runtime.proofs is not None
    peer = request.client.host if request.client else "unknown"
    consume_budgets(
        cast(Engine, request.app.state.engine),
        runtime.proofs,
        [(f"{label}-peer:{peer}", 30), (f"{label}:global", 240)],
        runtime.clock(),
    )


def provider_view(row: TenantOidcProvider) -> ProviderView:
    return ProviderView(
        id=row.id,
        name=row.name,
        issuer=row.issuer,
        client_id=row.client_id,
        client_secret_ref=row.client_secret_ref,
        allowed_domains=list(row.allowed_domains),
        groups_claim=row.groups_claim,
        role_mapping=dict(row.role_mapping),  # type: ignore[arg-type]
        enabled=row.enabled,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def identity_view(row: UserExternalIdentity) -> IdentityView:
    return IdentityView(
        id=row.id,
        provider_id=row.provider_id,
        user_id=row.user_id,
        subject=row.subject,
        created_at=row.created_at,
        last_login_at=row.last_login_at,
    )


# ------------------------------------------------------------------ sign-in routes


@oidc_router.get("/providers", response_model=PublicProviders)
def public_providers(
    request: Request,
    tenant_slug: str = Query(min_length=2, max_length=63, pattern=r"^[a-z][a-z0-9-]*$"),
) -> PublicProviders:
    runtime = security(request)
    _pre_session_budget(request, runtime, "oidc-list")
    with session_factory(request).begin() as session:
        rows = service.public_providers(session, tenant_slug)
        return PublicProviders(items=[PublicProvider(id=row.id, name=row.name) for row in rows])


@oidc_router.post("/start", response_model=OidcStartView)
def start(payload: OidcStart, request: Request, response: Response) -> OidcStartView:
    runtime = security(request)
    require_origin(request, runtime)
    assert runtime.proofs is not None
    _pre_session_budget(request, runtime, "oidc-start")
    with session_factory(request).begin() as session:
        started = service.start_login(
            session,
            runtime.proofs,
            _oidc(request),
            payload.tenant_slug,
            payload.provider_id,
            runtime.settings.web_origin,
            runtime.clock(),
        )
    response.set_cookie(
        _binding_name(runtime),
        started.binding,
        path="/",
        secure=runtime.settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
        max_age=BINDING_TTL,
    )
    return OidcStartView(authorization_url=started.authorization_url)


def _redirect(runtime: AuthRuntime, error: str | None = None) -> RedirectResponse:
    target = runtime.settings.web_origin + "/"
    if error is not None:
        target += "?" + urlencode({"oidc_error": error})
    response = RedirectResponse(target, status_code=303)
    response.delete_cookie(
        _binding_name(runtime),
        path="/",
        secure=runtime.settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    return response


@oidc_router.get("/callback", response_class=RedirectResponse, status_code=303, response_model=None)
def callback(
    request: Request,
    code: str | None = Query(default=None, max_length=2048),
    state: str | None = Query(default=None, max_length=256),
    error: str | None = Query(default=None, max_length=128),
) -> Response:
    """Authenticated only by the single-use state and the binding cookie (login CSRF guard).
    Every failure redirects with a short fixed code; the cause is audited, not echoed."""
    runtime = security(request)
    assert runtime.proofs is not None
    _pre_session_budget(request, runtime, "oidc-callback")
    factory = session_factory(request)
    now = runtime.clock()
    if error is not None or not code or not state:
        return _redirect(runtime, "invalid")
    with factory.begin() as session:
        pending = service.consume_state(
            session,
            runtime.proofs,
            state,
            request.cookies.get(_binding_name(runtime)),
            now,
        )
    if pending is None:
        return _redirect(runtime, "invalid")
    rid = request_id(request)
    if pending.suspended:
        with factory.begin() as session:
            service.deny(session, pending, rid)
        return _redirect(runtime, "suspended")
    claims = service.fetch_claims(
        _oidc(request), runtime.proofs, pending, code, runtime.settings.web_origin, now
    )
    if isinstance(claims, str):
        with factory.begin() as session:
            service.deny(session, pending, rid)
        return _redirect(runtime, claims)
    try:
        with factory.begin() as session:
            result = service.finish_login(
                session,
                runtime.proofs,
                runtime.passwords,
                pending,
                claims,
                runtime.clock(),
                runtime.settings.session_ttl_seconds,
                rid,
                request.cookies.get(runtime.cookie_name),
            )
    except IntegrityError:
        return _redirect(runtime, "invalid")
    if not isinstance(result, IssuedSession):
        return _redirect(runtime, result)
    response = _redirect(runtime)
    _cookie(response, runtime, result)
    return response


# ----------------------------------------------------------------- administration


@provider_router.get("", response_model=ProviderPage)
def list_providers(context: Administrator) -> ProviderPage:
    rows = service.list_providers(context.session, context.identity.scope)
    return ProviderPage(items=[provider_view(row) for row in rows])


@provider_router.post("", response_model=ProviderView, status_code=201)
def create_provider(
    payload: ProviderCreate, context: Administrator, request: Request
) -> ProviderView:
    admin_mutation_budget(request, context)
    row = service.create_provider(
        context.session,
        context.identity.scope,
        AuditActor(actor_type="user", user_id=context.identity.user.id),
        payload,
        context.runtime.clock(),
        request_id(request),
    )
    return provider_view(row)


@provider_router.get("/{provider_id}", response_model=ProviderView)
def provider_detail(provider_id: UUID, context: Administrator) -> ProviderView:
    return provider_view(service.get_provider(context.session, context.identity.scope, provider_id))


@provider_router.patch("/{provider_id}", response_model=ProviderView)
def update_provider(
    provider_id: UUID, payload: ProviderPatch, context: Administrator, request: Request
) -> ProviderView:
    admin_mutation_budget(request, context)
    row = service.update_provider(
        context.session,
        context.identity.scope,
        AuditActor(actor_type="user", user_id=context.identity.user.id),
        provider_id,
        payload,
        context.runtime.clock(),
        request_id(request),
    )
    return provider_view(row)


@provider_router.delete("/{provider_id}", response_model=OperationResult)
def delete_provider(provider_id: UUID, context: Administrator, request: Request) -> OperationResult:
    admin_mutation_budget(request, context)
    service.delete_provider(
        context.session,
        context.identity.scope,
        AuditActor(actor_type="user", user_id=context.identity.user.id),
        provider_id,
        request_id(request),
    )
    return OperationResult()


@provider_router.get("/{provider_id}/identities", response_model=IdentityPage)
def list_identities(provider_id: UUID, context: Administrator) -> IdentityPage:
    rows = service.list_identities(context.session, context.identity.scope, provider_id)
    return IdentityPage(items=[identity_view(row) for row in rows])


@provider_router.post("/{provider_id}/identities", response_model=IdentityView, status_code=201)
def link_identity(
    provider_id: UUID, payload: IdentityCreate, context: Administrator, request: Request
) -> IdentityView:
    admin_mutation_budget(request, context)
    row = service.link_identity(
        context.session,
        context.identity.scope,
        AuditActor(actor_type="user", user_id=context.identity.user.id),
        provider_id,
        payload,
        context.runtime.clock(),
        request_id(request),
    )
    return identity_view(row)


@provider_router.delete(
    "/{provider_id}/identities/{external_identity_id}", response_model=OperationResult
)
def unlink_identity(
    provider_id: UUID, external_identity_id: UUID, context: Administrator, request: Request
) -> OperationResult:
    admin_mutation_budget(request, context)
    service.unlink_identity(
        context.session,
        context.identity.scope,
        AuditActor(actor_type="user", user_id=context.identity.user.id),
        provider_id,
        external_identity_id,
        request_id(request),
    )
    return OperationResult()
