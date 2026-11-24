"""Tenant-scoped session authority and transactional access changes."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditHead
from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.models import BrowserSession, Role, User
from mediguard_api.auth.passwords import Passwords
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.auth.schemas import LoginRequest, UserPatch
from mediguard_api.errors import ApiError
from mediguard_api.mfa.challenges import issue_challenge
from mediguard_api.mfa.models import UserMfaFactor
from mediguard_api.tenancy.models import LifecycleState, Tenant
from mediguard_api.tenancy.repository import TenantScope, find_user_by_name
from mediguard_api.tenancy.service import require_active


@dataclass(frozen=True)
class Identity:
    scope: TenantScope
    user: User
    record: BrowserSession
    token: SecretStr


@dataclass(frozen=True)
class IssuedSession:
    token: SecretStr
    user: User
    record: BrowserSession


def lock_tenant(
    session: Session, scope: TenantScope, *, write: bool, key_only: bool = False
) -> None:
    if write and key_only:
        raise ValueError("tenant_lock_mode")
    # Writers serialize non-key changes; independent workers protect only head identity.
    head = session.scalar(
        select(AuditHead)
        .where(AuditHead.tenant_id == scope.tenant_id)
        .with_for_update(read=not write, key_share=write or key_only)
    )
    if head is None:
        raise ApiError(503, "unavailable", "Authentication is unavailable")


def resolve_session(
    session: Session, proofs: SessionProofs, raw: str | None, now: datetime, *, write: bool
) -> Identity:
    locator = proofs.locate(raw or "")
    if locator is None:
        raise ApiError(401, "unauthenticated", "Authentication required")
    # Reject invalid proofs before any SQL, then bound authorization's own
    # head/session/user locks before attempting the first tenant query.
    # A domain deadline cannot bound an earlier authorization lock wait.
    session.execute(text("SET LOCAL statement_timeout = '3s'"))
    session.execute(text("SET LOCAL lock_timeout = '1s'"))
    scope = TenantScope(locator.tenant_id)
    lock_tenant(session, scope, write=write)
    record = session.scalar(
        select(BrowserSession)
        .where(BrowserSession.tenant_id == scope.tenant_id, BrowserSession.id == locator.session_id)
        .with_for_update(read=not write)
    )
    if (
        record is None
        or record.revoked_at is not None
        or record.expires_at <= now
        or not proofs.matches_stored(raw or "", record.token_hash)
    ):
        raise ApiError(401, "unauthenticated", "Authentication required")
    user = session.scalar(
        select(User)
        .where(User.tenant_id == scope.tenant_id, User.id == record.user_id)
        .with_for_update(read=not write)
    )
    if user is None or not user.active or user.version != record.user_version:
        raise ApiError(401, "unauthenticated", "Authentication required")
    # Defense in depth: suspension also revokes every session, so this only fires on a race.
    require_active(session, scope)
    return Identity(scope, user, record, SecretStr(raw or ""))


def _issue(
    session: Session,
    proofs: SessionProofs,
    scope: TenantScope,
    user: User,
    now: datetime,
    expires_at: datetime,
    authenticated_at: datetime,
) -> IssuedSession:
    session_id = uuid4()
    token = proofs.issue(scope.tenant_id, session_id)
    record = BrowserSession(
        id=session_id,
        tenant_id=scope.tenant_id,
        user_id=user.id,
        token_hash=proofs.stored_hash(token),
        user_version=user.version,
        created_at=now,
        authenticated_at=authenticated_at,
        expires_at=expires_at,
    )
    session.add(record)
    session.flush()
    return IssuedSession(SecretStr(token), user, record)


@dataclass(frozen=True)
class LoginChallengeIssued:
    """A password was accepted but a second step is required; no session exists yet."""

    purpose: Literal["mfa", "enroll"]
    token: SecretStr
    expires_at: datetime

    def __repr__(self) -> str:
        return f"LoginChallengeIssued(purpose={self.purpose!r})"


def open_session(
    session: Session,
    proofs: SessionProofs,
    scope: TenantScope,
    user: User,
    now: datetime,
    request_id: UUID,
    ttl: int,
    previous_token: str | None,
) -> IssuedSession:
    """Shared by every sign-in path. Callers have verified credentials, MFA and tenant state."""
    locator = proofs.locate(previous_token or "")
    if locator and locator.tenant_id == scope.tenant_id:
        session.execute(
            update(BrowserSession)
            .where(
                BrowserSession.tenant_id == scope.tenant_id,
                BrowserSession.user_id == user.id,
                BrowserSession.id == locator.session_id,
                BrowserSession.token_hash.in_(proofs.stored_hash_candidates(previous_token or "")),
            )
            .values(revoked_at=now)
        )
    # Keep at most four previous active sessions; the new login becomes the fifth.
    overflow = (
        select(BrowserSession.id)
        .where(
            BrowserSession.tenant_id == scope.tenant_id,
            BrowserSession.user_id == user.id,
            BrowserSession.revoked_at.is_(None),
            BrowserSession.expires_at > now,
        )
        .order_by(BrowserSession.created_at.desc(), BrowserSession.id)
    )
    session.execute(
        update(BrowserSession)
        .where(
            BrowserSession.tenant_id == scope.tenant_id,
            BrowserSession.user_id == user.id,
            BrowserSession.id.in_(overflow.offset(4)),
        )
        .values(revoked_at=now)
    )
    issued = _issue(session, proofs, scope, user, now, now + timedelta(seconds=ttl), now)
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=user.id),
        action="auth.login",
        resource_type="session",
        resource_id=issued.record.id,
        request_id=request_id,
    )
    return issued


def login(
    session: Session,
    proofs: SessionProofs,
    passwords: Passwords,
    payload: LoginRequest,
    now: datetime,
    request_id: UUID,
    ttl: int,
    previous_token: str | None,
) -> IssuedSession | LoginChallengeIssued | Literal["suspended"] | None:
    """ "suspended" is returned only after valid credentials, so it reveals nothing to others.
    A user with an active TOTP factor, or any user of a tenant that requires MFA, receives a
    challenge instead of a session (ADR-0052). Users without MFA take the unchanged path."""
    tenant = session.execute(
        select(Tenant.id, Tenant.lifecycle_state, Tenant.mfa_required).where(
            Tenant.slug == payload.tenant_slug
        )
    ).one_or_none()
    if tenant is None:
        passwords.verify(payload.password.get_secret_value(), None)
        return None
    tenant_id = tenant.id
    scope = TenantScope(tenant_id)
    lock_tenant(session, scope, write=True)
    user = find_user_by_name(session, scope, payload.username)
    encoded = user.password_hash if user and user.active else None
    accepted = passwords.verify(payload.password.get_secret_value(), encoded)
    if user is None or not user.active or not accepted:
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            action="auth.login",
            resource_type="tenant",
            resource_id=tenant_id,
            request_id=request_id,
            metadata=AuditMetadata(outcome="denied", reason_code="invalid_credentials"),
        )
        return None
    if tenant.lifecycle_state != LifecycleState.ACTIVE.value:
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="user", user_id=user.id),
            action="auth.login",
            resource_type="tenant",
            resource_id=tenant_id,
            request_id=request_id,
            metadata=AuditMetadata(outcome="denied", reason_code="tenant_suspended"),
        )
        return "suspended"
    if passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash(payload.password.get_secret_value())
        append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="user", user_id=user.id),
            action="user.updated",
            resource_type="user",
            resource_id=user.id,
            request_id=request_id,
            metadata=AuditMetadata(fields_changed=("password_hash",)),
        )
    has_factor = session.scalar(
        select(UserMfaFactor.id).where(
            UserMfaFactor.tenant_id == scope.tenant_id,
            UserMfaFactor.user_id == user.id,
            UserMfaFactor.status == "active",
        )
    )
    if has_factor is not None or tenant.mfa_required:
        challenge = issue_challenge(
            session,
            proofs,
            scope,
            purpose="mfa" if has_factor is not None else "enroll",
            now=now,
            user_id=user.id,
        )
        return LoginChallengeIssued(
            "mfa" if has_factor is not None else "enroll",
            challenge.token,
            challenge.record.expires_at,
        )
    return open_session(session, proofs, scope, user, now, request_id, ttl, previous_token)


def logout(session: Session, identity: Identity, now: datetime, request_id: UUID) -> None:
    identity.record.revoked_at = now
    append_audit(
        session,
        identity.scope,
        actor=AuditActor(actor_type="user", user_id=identity.user.id),
        action="auth.logout",
        resource_type="session",
        resource_id=identity.record.id,
        request_id=request_id,
    )


def rotate(
    session: Session, proofs: SessionProofs, identity: Identity, now: datetime, request_id: UUID
) -> IssuedSession:
    identity.record.revoked_at = now
    issued = _issue(
        session,
        proofs,
        identity.scope,
        identity.user,
        now,
        identity.record.expires_at,
        identity.record.authenticated_at,
    )
    append_audit(
        session,
        identity.scope,
        actor=AuditActor(actor_type="user", user_id=identity.user.id),
        action="session.rotated",
        resource_type="session",
        resource_id=issued.record.id,
        request_id=request_id,
    )
    return issued


def change_access(
    session: Session,
    identity: Identity,
    target_id: UUID,
    patch: UserPatch,
    now: datetime,
    request_id: UUID,
) -> User:
    target = session.scalar(
        select(User)
        .where(User.tenant_id == identity.scope.tenant_id, User.id == target_id)
        .with_for_update()
    )
    if target is None:
        raise ApiError(404, "not_found", "Resource not found")
    if target.version != patch.version:
        raise ApiError(409, "version_conflict", "The user changed; refresh and retry")
    role = patch.role if patch.role is not None else target.role
    active = patch.active if patch.active is not None else target.active
    if target.role == role and target.active == active:
        return target
    if target.active and target.role is Role.ADMIN and (not active or role is not Role.ADMIN):
        count = session.scalar(
            select(func.count())
            .select_from(User)
            .where(
                User.tenant_id == identity.scope.tenant_id,
                User.active.is_(True),
                User.role == Role.ADMIN,
            )
        )
        if count is None or count <= 1:
            raise ApiError(409, "last_admin_required", "Keep at least one active administrator")
    target.role, target.active = role, active
    target.version += 1
    session.execute(
        update(BrowserSession)
        .where(
            BrowserSession.tenant_id == identity.scope.tenant_id,
            BrowserSession.user_id == target.id,
            BrowserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    append_audit(
        session,
        identity.scope,
        actor=AuditActor(actor_type="user", user_id=identity.user.id),
        action="user.updated",
        resource_type="user",
        resource_id=target.id,
        request_id=request_id,
        metadata=AuditMetadata(reason_code="access_changed", fields_changed=("role", "active")),
    )
    return target
