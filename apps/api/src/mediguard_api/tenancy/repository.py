from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditHead
from mediguard_api.auth.models import User
from mediguard_api.tenancy.models import Tenant


@dataclass(frozen=True)
class TenantScope:
    """Internal authority. HTTP handlers must obtain this from authenticated context."""

    tenant_id: UUID


def create_tenant(session: Session, *, tenant_id: UUID, slug: str, display_name: str) -> Tenant:
    """Provisioning-only; no public onboarding endpoint is implied."""
    tenant = Tenant(id=tenant_id, slug=slug, display_name=display_name)
    session.add(tenant)
    session.flush()
    session.add(AuditHead(tenant_id=tenant.id))
    session.flush()
    return tenant


def find_user(session: Session, scope: TenantScope, user_id: UUID) -> User | None:
    return session.scalar(select(User).where(User.tenant_id == scope.tenant_id, User.id == user_id))


def find_user_by_name(session: Session, scope: TenantScope, username: str) -> User | None:
    return session.scalar(
        select(User).where(User.tenant_id == scope.tenant_id, User.username == username)
    )


def list_users(session: Session, scope: TenantScope, *, limit: int = 100) -> list[User]:
    if not 1 <= limit <= 100:
        raise ValueError("User page size must be between 1 and 100")
    return list(
        session.scalars(
            select(User)
            .where(User.tenant_id == scope.tenant_id)
            .order_by(User.username, User.id)
            .limit(limit)
        )
    )
