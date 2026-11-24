from typing import cast
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import select, update
from sqlalchemy.engine import Engine

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import (
    Administrator,
    Authenticated,
    AuthRuntime,
    admin_mutation_budget,
    require_origin,
    security,
    session_factory,
)
from mediguard_api.auth.models import BrowserSession, User
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.auth.schemas import (
    LoginRequest,
    OperationResult,
    SessionView,
    UserCreate,
    UserPage,
    UserPatch,
    UserView,
)
from mediguard_api.auth.service import provision_user
from mediguard_api.auth.session_service import (
    IssuedSession,
    LoginChallengeIssued,
    change_access,
    login,
    logout,
    rotate,
)
from mediguard_api.errors import ApiError, ErrorEnvelope
from mediguard_api.mfa.schemas import MfaChallengeView
from mediguard_api.tenancy.repository import find_user

ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    code: {"model": ErrorEnvelope} for code in [400, 401, 403, 404, 409, 413, 415, 422, 429, 503]
}
auth_router = APIRouter(prefix="/api/v1/auth", tags=["auth"], responses=ERROR_RESPONSES)
users_router = APIRouter(prefix="/api/v1/users", tags=["users"], responses=ERROR_RESPONSES)


def request_id(request: Request) -> UUID:
    return UUID(request.state.request_id)


def _cookie(response: Response, runtime: AuthRuntime, issued: IssuedSession) -> None:
    response.set_cookie(
        runtime.cookie_name,
        issued.token.get_secret_value(),
        path="/",
        secure=runtime.settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
        max_age=max(0, int((issued.record.expires_at - runtime.clock()).total_seconds())),
    )


def _view(runtime: AuthRuntime, issued: IssuedSession) -> SessionView:
    assert runtime.proofs is not None
    return SessionView(
        user=UserView.from_user(issued.user),
        csrf_token=runtime.proofs.csrf(issued.token.get_secret_value()),
        expires_at=issued.record.expires_at,
    )


@auth_router.post("/login", response_model=SessionView | MfaChallengeView)
def login_route(
    payload: LoginRequest, request: Request, response: Response
) -> SessionView | MfaChallengeView:
    runtime = security(request)
    require_origin(request, runtime)
    assert runtime.proofs is not None
    factory = session_factory(request)
    peer = request.client.host if request.client else "unknown"
    consume_budgets(
        cast(Engine, request.app.state.engine),
        runtime.proofs,
        [
            (f"credential:{payload.tenant_slug}:{payload.username}", 5),
            (f"peer:{peer}", 30),
            ("login:global", 120),
        ],
        runtime.clock(),
    )
    with factory.begin() as session:
        issued = login(
            session,
            runtime.proofs,
            runtime.passwords,
            payload,
            runtime.clock(),
            request_id(request),
            runtime.settings.session_ttl_seconds,
            request.cookies.get(runtime.cookie_name),
        )
        view = _view(runtime, issued) if isinstance(issued, IssuedSession) else None
    # A failure is raised after the transaction so denied-login audit records persist.
    if issued is None:
        raise ApiError(401, "invalid_credentials", "Invalid credentials")
    if isinstance(issued, LoginChallengeIssued):
        # No session or cookie exists until the second step succeeds (ADR-0052).
        response.headers["Cache-Control"] = "no-store"
        return MfaChallengeView(
            status="mfa_required" if issued.purpose == "mfa" else "mfa_enrollment_required",
            challenge_token=issued.token.get_secret_value(),
            expires_at=issued.expires_at,
        )
    if not isinstance(issued, IssuedSession):
        raise ApiError(403, "tenant_suspended", "This tenant is suspended")
    _cookie(response, runtime, issued)
    assert view is not None
    return view


@auth_router.get("/me", response_model=SessionView)
def me(context: Authenticated) -> SessionView:
    assert context.runtime.proofs is not None
    return SessionView(
        user=UserView.from_user(context.identity.user),
        csrf_token=context.runtime.proofs.csrf(context.identity.token.get_secret_value()),
        expires_at=context.identity.record.expires_at,
    )


@auth_router.post("/logout", response_model=OperationResult)
def logout_route(context: Authenticated, request: Request, response: Response) -> OperationResult:
    logout(context.session, context.identity, context.runtime.clock(), request_id(request))
    response.delete_cookie(
        context.runtime.cookie_name,
        path="/",
        secure=context.runtime.settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    return OperationResult()


@auth_router.post("/rotate-session", response_model=SessionView)
def rotate_route(context: Authenticated, request: Request, response: Response) -> SessionView:
    assert context.runtime.proofs is not None
    issued = rotate(
        context.session,
        context.runtime.proofs,
        context.identity,
        context.runtime.clock(),
        request_id(request),
    )
    _cookie(response, context.runtime, issued)
    return _view(context.runtime, issued)


@users_router.get("", response_model=UserPage)
def users(
    context: Administrator, limit: int = Query(default=50, ge=1, le=100), after: UUID | None = None
) -> UserPage:
    query = select(User).where(User.tenant_id == context.identity.scope.tenant_id)
    if after is not None:
        query = query.where(User.id > after)
    rows = list(context.session.scalars(query.order_by(User.id).limit(limit + 1)))
    return UserPage(
        items=[UserView.from_user(row) for row in rows[:limit]],
        next_cursor=rows[limit - 1].id if len(rows) > limit else None,
    )


@users_router.get("/{user_id}", response_model=UserView)
def user_detail(user_id: UUID, context: Administrator) -> UserView:
    user = find_user(context.session, context.identity.scope, user_id)
    if user is None:
        raise ApiError(404, "not_found", "Resource not found")
    return UserView.from_user(user)


@users_router.post("", response_model=UserView, status_code=201)
def create_user(payload: UserCreate, context: Administrator, request: Request) -> UserView:
    admin_mutation_budget(request, context)
    user = provision_user(
        context.session,
        context.identity.scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        user_id=uuid4(),
        username=payload.username,
        display_name=payload.display_name,
        password_hash=context.runtime.passwords.hash(payload.password.get_secret_value()),
        role=payload.role,
        request_id=request_id(request),
    )
    return UserView.from_user(user)


@users_router.patch("/{user_id}", response_model=UserView)
def update_user(
    user_id: UUID, payload: UserPatch, context: Administrator, request: Request, response: Response
) -> UserView:
    admin_mutation_budget(request, context)
    user = change_access(
        context.session,
        context.identity,
        user_id,
        payload,
        context.runtime.clock(),
        request_id(request),
    )
    if user.id == context.identity.user.id and user.version != context.identity.record.user_version:
        response.delete_cookie(
            context.runtime.cookie_name,
            path="/",
            secure=context.runtime.settings.session_cookie_secure,
            httponly=True,
            samesite="lax",
        )
    return UserView.from_user(user)


@users_router.post("/{user_id}/revoke-sessions", response_model=OperationResult)
def revoke_sessions(user_id: UUID, context: Administrator, request: Request) -> OperationResult:
    admin_mutation_budget(request, context)
    user = find_user(context.session, context.identity.scope, user_id)
    if user is None:
        raise ApiError(404, "not_found", "Resource not found")
    context.session.execute(
        update(BrowserSession)
        .where(
            BrowserSession.tenant_id == context.identity.scope.tenant_id,
            BrowserSession.user_id == user.id,
            BrowserSession.revoked_at.is_(None),
        )
        .values(revoked_at=context.runtime.clock())
    )
    append_audit(
        context.session,
        context.identity.scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action="session.revoked",
        resource_type="user",
        resource_id=user.id,
        request_id=request_id(request),
        metadata=AuditMetadata(reason_code="credential_revoked"),
    )
    return OperationResult()
