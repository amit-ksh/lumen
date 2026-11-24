"""Function-scoped authorization: domain/audit commits precede HTTP success."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from mediguard_api.auth.models import Role
from mediguard_api.auth.passwords import Passwords
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.auth.session_service import Identity, resolve_session
from mediguard_api.errors import ApiError
from mediguard_api.mfa.vault import MfaVault
from mediguard_api.settings import Settings


@dataclass
class AuthRuntime:
    settings: Settings
    passwords: Passwords
    proofs: SessionProofs | None
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    mfa_vault: MfaVault | None = None

    @property
    def cookie_name(self) -> str:
        return (
            "__Host-mediguard_session"
            if self.settings.session_cookie_secure
            else "mediguard_session"
        )


@dataclass(frozen=True)
class AuthContext:
    session: Session
    identity: Identity
    runtime: AuthRuntime


def security(request: Request) -> AuthRuntime:
    runtime = cast(AuthRuntime, request.app.state.auth)
    if runtime.proofs is None:
        raise ApiError(503, "unavailable", "Authentication is unavailable")
    return runtime


def require_origin(request: Request, runtime: AuthRuntime) -> None:
    if request.headers.get("origin") != runtime.settings.web_origin:
        raise ApiError(403, "origin_rejected", "Request origin is not allowed")


def session_factory(request: Request) -> sessionmaker[Session]:
    engine = cast(Engine | None, request.app.state.engine)
    if engine is None:
        raise ApiError(503, "unavailable", "Database is unavailable")
    return cast(sessionmaker[Session], request.app.state.session_factory)


def authenticated(request: Request) -> Iterator[AuthContext]:
    runtime = security(request)
    assert runtime.proofs is not None
    write = request.method not in {"GET", "HEAD", "OPTIONS"}
    with session_factory(request).begin() as session:
        identity = resolve_session(
            session,
            runtime.proofs,
            request.cookies.get(runtime.cookie_name),
            runtime.clock(),
            write=write,
        )
        if write:
            require_origin(request, runtime)
            if not runtime.proofs.check_csrf(
                identity.token.get_secret_value(), request.headers.get("x-csrf-token")
            ):
                raise ApiError(403, "csrf_rejected", "CSRF token is missing or invalid")
        yield AuthContext(session, identity, runtime)


Authenticated = Annotated[AuthContext, Depends(authenticated, scope="function")]


def require_admin(context: Authenticated) -> AuthContext:
    if context.identity.user.role is not Role.ADMIN:
        raise ApiError(403, "forbidden", "Administrator role required")
    return context


Administrator = Annotated[AuthContext, Depends(require_admin)]


def require_analyst(context: Authenticated) -> AuthContext:
    if context.identity.user.role not in {Role.ADMIN, Role.ANALYST}:
        raise ApiError(403, "forbidden", "Analyst role required")
    return context


Analyst = Annotated[AuthContext, Depends(require_analyst)]


def metadata_read_budget(request: Request, context: AuthContext) -> None:
    assert context.runtime.proofs is not None
    consume_budgets(
        cast(Engine, request.app.state.engine),
        context.runtime.proofs,
        [
            (f"metadata-user:{context.identity.scope.tenant_id}:{context.identity.user.id}", 120),
            (f"metadata-tenant:{context.identity.scope.tenant_id}", 600),
        ],
        context.runtime.clock(),
    )


def investigation_read_budget(request: Request, context: AuthContext) -> None:
    assert context.runtime.proofs is not None
    consume_budgets(
        cast(Engine, request.app.state.engine),
        context.runtime.proofs,
        [
            (
                f"investigation-user:{context.identity.scope.tenant_id}:{context.identity.user.id}",
                120,
            ),
            (f"investigation-tenant:{context.identity.scope.tenant_id}", 600),
        ],
        context.runtime.clock(),
    )


def admin_mutation_budget(request: Request, context: AuthContext) -> None:
    assert context.runtime.proofs is not None
    consume_budgets(
        cast(Engine, request.app.state.engine),
        context.runtime.proofs,
        [(f"admin:{context.identity.scope.tenant_id}:{context.identity.user.id}", 30)],
        context.runtime.clock(),
    )


def investigation_write_budget(request: Request, context: AuthContext) -> None:
    assert context.runtime.proofs is not None
    consume_budgets(
        cast(Engine, request.app.state.engine),
        context.runtime.proofs,
        [
            (
                f"investigation-write-user:{context.identity.scope.tenant_id}:{context.identity.user.id}",
                30,
            ),
            (f"investigation-write-tenant:{context.identity.scope.tenant_id}", 300),
        ],
        context.runtime.clock(),
    )
