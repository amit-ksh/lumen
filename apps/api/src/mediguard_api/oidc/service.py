"""OIDC lab sign-in and provider administration (ADR-0052).

External identities map to local users only by (issuer, subject) within one tenant. The
IdP never creates administrators and never changes the role of an existing user: roles come
from the local user, and just-in-time provisioning is limited to analyst and viewer through
the provider's explicit group mapping.
"""

import base64
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.models import Role, User
from mediguard_api.auth.passwords import Passwords
from mediguard_api.auth.proofs import SessionProofs
from mediguard_api.auth.service import provision_user
from mediguard_api.auth.session_service import IssuedSession, lock_tenant, open_session
from mediguard_api.errors import ApiError
from mediguard_api.mfa.challenges import issue_challenge, load_challenge, parse_token
from mediguard_api.oidc import jwt
from mediguard_api.oidc.discovery import (
    DiscoveryError,
    OidcRuntime,
    authorization_url,
    discover,
    exchange_code,
    fetch_jwks,
)
from mediguard_api.oidc.models import TenantOidcProvider, UserExternalIdentity
from mediguard_api.oidc.schemas import IdentityCreate, ProviderCreate, ProviderPatch
from mediguard_api.secretstore import SecretError
from mediguard_api.tenancy.models import LifecycleState, Tenant
from mediguard_api.tenancy.repository import TenantScope, find_user, find_user_by_name

FailureCode = Literal["invalid", "role_unmapped", "suspended", "unavailable"]
USERNAME = re.compile(r"^[a-z0-9][a-z0-9_.@+-]{0,253}$")
ROLE_RANK = {"viewer": 1, "analyst": 2}


def callback_uri(web_origin: str) -> str:
    return f"{web_origin}/api/v1/auth/oidc/callback"


# ------------------------------------------------------------------ administration


def _view_missing() -> ApiError:
    return ApiError(404, "not_found", "Resource not found")


def get_provider(
    session: Session, scope: TenantScope, provider_id: UUID, *, lock: bool = False
) -> TenantOidcProvider:
    query = select(TenantOidcProvider).where(
        TenantOidcProvider.tenant_id == scope.tenant_id, TenantOidcProvider.id == provider_id
    )
    provider = session.scalar(query.with_for_update() if lock else query)
    if provider is None:
        raise _view_missing()
    return provider


def list_providers(session: Session, scope: TenantScope) -> list[TenantOidcProvider]:
    return list(
        session.scalars(
            select(TenantOidcProvider)
            .where(TenantOidcProvider.tenant_id == scope.tenant_id)
            .order_by(TenantOidcProvider.name, TenantOidcProvider.id)
            .limit(50)
        )
    )


def create_provider(
    session: Session,
    scope: TenantScope,
    actor: AuditActor,
    payload: ProviderCreate,
    now: datetime,
    request_id: UUID,
) -> TenantOidcProvider:
    provider = TenantOidcProvider(
        id=uuid4(),
        tenant_id=scope.tenant_id,
        name=payload.name.strip(),
        issuer=payload.issuer,
        client_id=payload.client_id,
        client_secret_ref=payload.client_secret_ref,
        allowed_domains=[domain for domain in payload.allowed_domains],
        groups_claim=payload.groups_claim,
        role_mapping=dict(payload.role_mapping),
        enabled=payload.enabled,
        version=1,
        created_at=now,
        updated_at=now,
    )
    session.add(provider)
    session.flush()
    append_audit(
        session,
        scope,
        actor=actor,
        action="oidc_provider.created",
        resource_type="oidc_provider",
        resource_id=provider.id,
        request_id=request_id,
        metadata=AuditMetadata(
            fields_changed=("name", "issuer", "client_id", "client_secret_ref", "role_mapping")
        ),
    )
    return provider


def update_provider(
    session: Session,
    scope: TenantScope,
    actor: AuditActor,
    provider_id: UUID,
    patch: ProviderPatch,
    now: datetime,
    request_id: UUID,
) -> TenantOidcProvider:
    provider = get_provider(session, scope, provider_id, lock=True)
    if provider.version != patch.version:
        raise ApiError(409, "version_conflict", "The provider changed; refresh and retry")
    changed: list[str] = []
    for field in sorted(patch.model_fields_set - {"version"}):
        value = getattr(patch, field)
        if field == "name":
            value = value.strip()
        if getattr(provider, field) != value:
            setattr(provider, field, list(value) if field == "allowed_domains" else value)
            changed.append(field)
    if changed:
        provider.version += 1
        provider.updated_at = now
        session.flush()
        append_audit(
            session,
            scope,
            actor=actor,
            action="oidc_provider.updated",
            resource_type="oidc_provider",
            resource_id=provider.id,
            request_id=request_id,
            metadata=AuditMetadata(fields_changed=tuple(changed)),
        )
    return provider


def delete_provider(
    session: Session, scope: TenantScope, actor: AuditActor, provider_id: UUID, request_id: UUID
) -> None:
    provider = get_provider(session, scope, provider_id, lock=True)
    linked = session.scalar(
        select(UserExternalIdentity.id)
        .where(
            UserExternalIdentity.tenant_id == scope.tenant_id,
            UserExternalIdentity.provider_id == provider.id,
        )
        .limit(1)
    )
    if linked is not None:
        raise ApiError(409, "provider_in_use", "Unlink the external identities first")
    session.delete(provider)
    session.flush()
    append_audit(
        session,
        scope,
        actor=actor,
        action="oidc_provider.deleted",
        resource_type="oidc_provider",
        resource_id=provider_id,
        request_id=request_id,
    )


def list_identities(
    session: Session, scope: TenantScope, provider_id: UUID
) -> list[UserExternalIdentity]:
    get_provider(session, scope, provider_id)
    return list(
        session.scalars(
            select(UserExternalIdentity)
            .where(
                UserExternalIdentity.tenant_id == scope.tenant_id,
                UserExternalIdentity.provider_id == provider_id,
            )
            .order_by(UserExternalIdentity.created_at, UserExternalIdentity.id)
            .limit(100)
        )
    )


def link_identity(
    session: Session,
    scope: TenantScope,
    actor: AuditActor,
    provider_id: UUID,
    payload: IdentityCreate,
    now: datetime,
    request_id: UUID,
) -> UserExternalIdentity:
    provider = get_provider(session, scope, provider_id)
    user = find_user(session, scope, payload.user_id)
    if user is None:
        raise _view_missing()
    identity = UserExternalIdentity(
        id=uuid4(),
        tenant_id=scope.tenant_id,
        user_id=user.id,
        provider_id=provider.id,
        issuer=provider.issuer,
        subject=payload.subject,
        created_at=now,
    )
    session.add(identity)
    session.flush()
    append_audit(
        session,
        scope,
        actor=actor,
        action="oidc_identity.linked",
        resource_type="oidc_identity",
        resource_id=identity.id,
        request_id=request_id,
    )
    return identity


def unlink_identity(
    session: Session,
    scope: TenantScope,
    actor: AuditActor,
    provider_id: UUID,
    identity_id: UUID,
    request_id: UUID,
) -> None:
    identity = session.scalar(
        select(UserExternalIdentity)
        .where(
            UserExternalIdentity.tenant_id == scope.tenant_id,
            UserExternalIdentity.provider_id == provider_id,
            UserExternalIdentity.id == identity_id,
        )
        .with_for_update()
    )
    if identity is None:
        raise _view_missing()
    session.delete(identity)
    session.flush()
    append_audit(
        session,
        scope,
        actor=actor,
        action="oidc_identity.unlinked",
        resource_type="oidc_identity",
        resource_id=identity_id,
        request_id=request_id,
    )


# ---------------------------------------------------------------------- sign-in


def public_providers(session: Session, tenant_slug: str) -> list[TenantOidcProvider]:
    tenant = session.execute(
        select(Tenant.id, Tenant.lifecycle_state).where(Tenant.slug == tenant_slug)
    ).one_or_none()
    if tenant is None or tenant.lifecycle_state != LifecycleState.ACTIVE.value:
        return []
    return list(
        session.scalars(
            select(TenantOidcProvider)
            .where(TenantOidcProvider.tenant_id == tenant.id, TenantOidcProvider.enabled.is_(True))
            .order_by(TenantOidcProvider.name)
            .limit(10)
        )
    )


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


@dataclass(frozen=True)
class Started:
    authorization_url: str
    binding: str


def start_login(
    session: Session,
    proofs: SessionProofs,
    oidc: OidcRuntime,
    tenant_slug: str,
    provider_id: UUID,
    web_origin: str,
    now: datetime,
) -> Started:
    """Unknown, disabled and suspended all look the same: no tenant or provider oracle."""
    unavailable = ApiError(404, "oidc_unavailable", "Single sign-on is not available")
    tenant = session.execute(
        select(Tenant.id, Tenant.lifecycle_state).where(Tenant.slug == tenant_slug)
    ).one_or_none()
    if tenant is None or tenant.lifecycle_state != LifecycleState.ACTIVE.value:
        raise unavailable
    scope = TenantScope(tenant.id)
    provider = session.scalar(
        select(TenantOidcProvider).where(
            TenantOidcProvider.tenant_id == scope.tenant_id,
            TenantOidcProvider.id == provider_id,
            TenantOidcProvider.enabled.is_(True),
        )
    )
    if provider is None:
        raise unavailable
    try:
        endpoints = discover(oidc, provider.issuer)
    except DiscoveryError:
        raise ApiError(503, "oidc_unavailable", "Single sign-on is not available") from None
    binding = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(24)
    lock_tenant(session, scope, write=False)
    issued = issue_challenge(
        session,
        proofs,
        scope,
        purpose="oidc",
        now=now,
        provider_id=provider.id,
        binding_hash=proofs.binding_hash(binding),
        nonce=nonce,
    )
    state = issued.token.get_secret_value()
    url = authorization_url(
        endpoints,
        client_id=provider.client_id,
        redirect_uri=callback_uri(web_origin),
        state=state,
        nonce=nonce,
        challenge=pkce_challenge(proofs.pkce_verifier(state)),
    )
    return Started(url, binding)


@dataclass(frozen=True)
class Pending:
    """What survives phase one: the consumed challenge's facts, with no database handles."""

    scope: TenantScope
    provider_id: UUID
    issuer: str
    client_id: str
    secret_ref: str
    groups_claim: str
    nonce: str
    state: str
    suspended: bool


def consume_state(
    session: Session,
    proofs: SessionProofs,
    state: str,
    binding: str | None,
    now: datetime,
) -> Pending | None:
    """Phase one: the state is single-use even when everything after it fails."""
    parsed = parse_token(state)
    if parsed is None:
        return None
    scope = TenantScope(parsed[0])
    challenge = load_challenge(session, proofs, state, now, purposes=("oidc",))
    if challenge is None or challenge.provider_id is None or challenge.nonce is None:
        return None
    challenge.consumed_at = now
    if (
        binding is None
        or challenge.binding_hash is None
        or not hmac.compare_digest(challenge.binding_hash, proofs.binding_hash(binding))
    ):
        return None
    provider = session.scalar(
        select(TenantOidcProvider).where(
            TenantOidcProvider.tenant_id == scope.tenant_id,
            TenantOidcProvider.id == challenge.provider_id,
            TenantOidcProvider.enabled.is_(True),
        )
    )
    if provider is None:
        return None
    state_value = session.scalar(select(Tenant.lifecycle_state).where(Tenant.id == scope.tenant_id))
    return Pending(
        scope,
        provider.id,
        provider.issuer,
        provider.client_id,
        provider.client_secret_ref,
        provider.groups_claim,
        challenge.nonce,
        state,
        state_value != LifecycleState.ACTIVE.value,
    )


def fetch_claims(
    oidc: OidcRuntime,
    proofs: SessionProofs,
    pending: Pending,
    code: str,
    web_origin: str,
    now: datetime,
) -> jwt.Claims | FailureCode:
    """Phase two: no database transaction is open while the issuer is contacted."""
    try:
        secret = oidc.resolver.resolve(pending.secret_ref)
        endpoints = discover(oidc, pending.issuer)
        token = exchange_code(
            oidc,
            endpoints,
            client_id=pending.client_id,
            client_secret=secret,
            code=code,
            redirect_uri=callback_uri(web_origin),
            verifier=proofs.pkce_verifier(pending.state),
        )
    except (SecretError, DiscoveryError):
        return "unavailable"
    try:
        keys = (
            fetch_jwks(oidc, endpoints)
            if endpoints.jwks and jwt.peek_algorithm(token) == "RS256"
            else None
        )
    except DiscoveryError:
        return "unavailable"
    try:
        return jwt.verify_id_token(
            token,
            secret.get_secret_value().encode("utf-8"),
            jwks=keys,
            issuer=pending.issuer,
            client_id=pending.client_id,
            nonce=pending.nonce,
            now=now,
            groups_claim=pending.groups_claim,
        )
    except jwt.TokenError:
        return "invalid"


def _deny(
    session: Session, scope: TenantScope, request_id: UUID, user_id: UUID | None = None
) -> None:
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=user_id)
        if user_id
        else AuditActor(actor_type="system"),
        action="auth.oidc_login",
        resource_type="tenant",
        resource_id=scope.tenant_id,
        request_id=request_id,
        metadata=AuditMetadata(outcome="denied", reason_code="oidc_denied"),
    )


def finish_login(
    session: Session,
    proofs: SessionProofs,
    passwords: Passwords,
    pending: Pending,
    claims: jwt.Claims,
    now: datetime,
    ttl: int,
    request_id: UUID,
    previous_token: str | None,
) -> IssuedSession | FailureCode:
    """Phase three: map the verified (issuer, subject) to a local user and open a session."""
    scope = pending.scope
    lock_tenant(session, scope, write=True)
    tenant_state = session.scalar(
        select(Tenant.lifecycle_state).where(Tenant.id == scope.tenant_id)
    )
    if tenant_state != LifecycleState.ACTIVE.value:
        _deny(session, scope, request_id)
        return "suspended"
    provider = session.scalar(
        select(TenantOidcProvider).where(
            TenantOidcProvider.tenant_id == scope.tenant_id,
            TenantOidcProvider.id == pending.provider_id,
            TenantOidcProvider.enabled.is_(True),
        )
    )
    if provider is None:
        _deny(session, scope, request_id)
        return "invalid"
    identity = session.scalar(
        select(UserExternalIdentity).where(
            UserExternalIdentity.tenant_id == scope.tenant_id,
            UserExternalIdentity.issuer == provider.issuer,
            UserExternalIdentity.subject == claims.subject,
        )
    )
    if identity is not None:
        user = find_user(session, scope, identity.user_id)
        if user is None or not user.active or identity.provider_id != provider.id:
            _deny(session, scope, request_id)
            return "invalid"
    else:
        created = _provision(session, passwords, provider, claims, scope, now, request_id)
        if isinstance(created, str):
            _deny(session, scope, request_id)
            return created
        user, identity = created
    identity.last_login_at = now
    append_audit(
        session,
        scope,
        actor=AuditActor(actor_type="user", user_id=user.id),
        action="auth.oidc_login",
        resource_type="oidc_identity",
        resource_id=identity.id,
        request_id=request_id,
    )
    return open_session(session, proofs, scope, user, now, request_id, ttl, previous_token)


def _provision(
    session: Session,
    passwords: Passwords,
    provider: TenantOidcProvider,
    claims: jwt.Claims,
    scope: TenantScope,
    now: datetime,
    request_id: UUID,
) -> tuple[User, UserExternalIdentity] | FailureCode:
    """Just-in-time user creation: verified email in an allowed domain and a mapped group.
    A mapping to administrator is never honoured, even if stored data says otherwise."""
    email = claims.email
    if email is None or not claims.email_verified or "@" not in email:
        return "invalid"
    if email.rsplit("@", 1)[1] not in provider.allowed_domains:
        return "invalid"
    mapped = [
        role for group in claims.groups if (role := provider.role_mapping.get(group)) in ROLE_RANK
    ]
    if not mapped:
        return "role_unmapped"
    role = Role(max(mapped, key=lambda item: ROLE_RANK[item]))
    if not USERNAME.fullmatch(email) or find_user_by_name(session, scope, email) is not None:
        return "invalid"
    display = "".join(ch for ch in (claims.name or email) if ch.isprintable()).strip()[:100]
    user = provision_user(
        session,
        scope,
        actor=AuditActor(actor_type="system"),
        user_id=uuid4(),
        username=email,
        display_name=display or email,
        # Not a usable password: this account signs in through the identity provider only.
        password_hash=passwords.hash(secrets.token_urlsafe(48)),
        role=role,
        request_id=request_id,
    )
    identity = UserExternalIdentity(
        id=uuid4(),
        tenant_id=scope.tenant_id,
        user_id=user.id,
        provider_id=provider.id,
        issuer=provider.issuer,
        subject=claims.subject,
        created_at=now,
    )
    session.add(identity)
    session.flush()
    return user, identity


def deny(session: Session, pending: Pending, request_id: UUID) -> None:
    """Records a denied attempt after the state was consumed (issuer failure, suspension)."""
    lock_tenant(session, pending.scope, write=True)
    _deny(session, pending.scope, request_id)
