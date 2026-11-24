"""Completing a login challenge: second factor, or enrollment under an MFA-required policy."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthRuntime
from mediguard_api.auth.models import User
from mediguard_api.auth.rate_limits import consume_budgets
from mediguard_api.auth.session_service import IssuedSession, lock_tenant, open_session
from mediguard_api.mfa.challenges import MAX_ATTEMPTS, load_challenge, parse_token
from mediguard_api.mfa.models import LoginChallenge
from mediguard_api.mfa.service import (
    Enrollment,
    begin_enrollment,
    check_second_factor,
    confirm_enrollment,
    require_vault,
)
from mediguard_api.tenancy.models import LifecycleState, Tenant
from mediguard_api.tenancy.repository import TenantScope


@dataclass(frozen=True)
class Completed:
    issued: IssuedSession
    recovery_codes: list[str] | None = None


Outcome = Completed | Literal["denied", "suspended"]


def _load(
    session: Session,
    runtime: AuthRuntime,
    token: str,
    now: datetime,
    purposes: tuple[Literal["mfa", "enroll"], ...],
) -> tuple[TenantScope, LoginChallenge, User] | None:
    assert runtime.proofs is not None
    parsed = parse_token(token)
    if parsed is None:
        return None
    scope = TenantScope(parsed[0])
    lock_tenant(session, scope, write=True)
    challenge = load_challenge(session, runtime.proofs, token, now, purposes=purposes)
    if challenge is None or challenge.user_id is None:
        return None
    user = session.scalar(
        select(User).where(User.tenant_id == scope.tenant_id, User.id == challenge.user_id)
    )
    if user is None or not user.active:
        return None
    return scope, challenge, user


def _tenant_suspended(session: Session, scope: TenantScope) -> bool:
    state = session.scalar(select(Tenant.lifecycle_state).where(Tenant.id == scope.tenant_id))
    return state != LifecycleState.ACTIVE.value


def _deny_suspended(
    session: Session,
    scope: TenantScope,
    challenge: LoginChallenge,
    user: User,
    now: datetime,
    request_id: UUID,
) -> None:
    challenge.consumed_at = now
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=user.id),
        action="auth.login",
        resource_type="tenant",
        resource_id=scope.tenant_id,
        request_id=request_id,
        metadata=AuditMetadata(outcome="denied", reason_code="tenant_suspended"),
    )


def _user_budget(engine: Engine, runtime: AuthRuntime, scope: TenantScope, user: User) -> None:
    assert runtime.proofs is not None
    consume_budgets(
        engine,
        runtime.proofs,
        [(f"mfa-user:{scope.tenant_id}:{user.id}", 10)],
        runtime.clock(),
    )


def verify_challenge(
    session: Session,
    engine: Engine,
    runtime: AuthRuntime,
    token: str,
    code: str,
    request_id: UUID,
    previous_token: str | None,
) -> Outcome:
    assert runtime.proofs is not None
    now = runtime.clock()
    loaded = _load(session, runtime, token, now, ("mfa",))
    if loaded is None:
        return "denied"
    scope, challenge, user = loaded
    _user_budget(engine, runtime, scope, user)
    if not check_second_factor(
        session, runtime.proofs, runtime.mfa_vault, scope, user.id, code, now
    ):
        challenge.attempts += 1
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="user", user_id=user.id),
            action="auth.login",
            resource_type="tenant",
            resource_id=scope.tenant_id,
            request_id=request_id,
            metadata=AuditMetadata(outcome="denied", reason_code="mfa_failed"),
        )
        if challenge.attempts >= MAX_ATTEMPTS:
            challenge.consumed_at = now
        return "denied"
    challenge.consumed_at = now
    if _tenant_suspended(session, scope):
        _deny_suspended(session, scope, challenge, user, now, request_id)
        return "suspended"
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=user.id),
        action="auth.mfa_verified",
        resource_type="user",
        resource_id=user.id,
        request_id=request_id,
    )
    issued = open_session(
        session,
        runtime.proofs,
        scope,
        user,
        now,
        request_id,
        runtime.settings.session_ttl_seconds,
        previous_token,
    )
    return Completed(issued)


def challenge_enrollment_begin(
    session: Session, runtime: AuthRuntime, token: str
) -> Enrollment | None:
    now = runtime.clock()
    vault = require_vault(runtime.mfa_vault)
    loaded = _load(session, runtime, token, now, ("enroll",))
    if loaded is None:
        return None
    scope, _, user = loaded
    return begin_enrollment(session, vault, scope, user, now)


def challenge_enrollment_confirm(
    session: Session,
    engine: Engine,
    runtime: AuthRuntime,
    token: str,
    code: str,
    request_id: UUID,
    previous_token: str | None,
) -> Outcome:
    assert runtime.proofs is not None
    now = runtime.clock()
    vault = require_vault(runtime.mfa_vault)
    loaded = _load(session, runtime, token, now, ("enroll",))
    if loaded is None:
        return "denied"
    scope, challenge, user = loaded
    _user_budget(engine, runtime, scope, user)
    if _tenant_suspended(session, scope):
        _deny_suspended(session, scope, challenge, user, now, request_id)
        return "suspended"
    codes = confirm_enrollment(session, runtime.proofs, vault, scope, user, code, now, request_id)
    if codes is None:
        challenge.attempts += 1
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="user", user_id=user.id),
            action="auth.login",
            resource_type="tenant",
            resource_id=scope.tenant_id,
            request_id=request_id,
            metadata=AuditMetadata(outcome="denied", reason_code="mfa_failed"),
        )
        if challenge.attempts >= MAX_ATTEMPTS:
            challenge.consumed_at = now
        return "denied"
    challenge.consumed_at = now
    issued = open_session(
        session,
        runtime.proofs,
        scope,
        user,
        now,
        request_id,
        runtime.settings.session_ttl_seconds,
        previous_token,
    )
    return Completed(issued, codes)
