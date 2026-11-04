"""User provisioning domain primitive; HTTP role/session enforcement is the next increment."""

from uuid import UUID

from sqlalchemy.orm import Session

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.models import Role, User
from mediguard_api.tenancy.repository import TenantScope


def provision_user(
    session: Session,
    scope: TenantScope,
    *,
    actor: AuditActor,
    user_id: UUID,
    username: str,
    display_name: str,
    password_hash: str,
    role: Role,
    request_id: UUID,
) -> User:
    """Internal provisioning only. Receives a reviewed Argon2id hash, never a raw password."""
    if not session.in_transaction():
        raise RuntimeError("Provisioning requires a domain transaction")
    user = User(
        id=user_id,
        tenant_id=scope.tenant_id,
        username=username,
        display_name=display_name,
        password_hash=password_hash,
        role=role,
    )
    session.add(user)
    session.flush()
    append_audit(
        session,
        scope,
        actor=actor,
        action="user.created",
        resource_type="user",
        resource_id=user.id,
        request_id=request_id,
        metadata=AuditMetadata(
            fields_changed=("username", "display_name", "role", "password_hash")
        ),
    )
    return user
