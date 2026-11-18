"""A closed cosmetic preference, never a runtime/security configuration editor."""

from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select, text

from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit
from mediguard_api.auth.dependencies import AuthContext
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.errors import ApiError
from mediguard_api.retention.eligibility import current_policy
from mediguard_api.tenancy.models import Tenant
from mediguard_api.workspace.models import WorkspaceSettings
from mediguard_api.workspace.schemas import (
    BoundaryFacts,
    ConfiguredWorkspace,
    InheritedWorkspace,
    WorkspaceContext,
    WorkspacePatch,
    WorkspaceResult,
)


def deadline(context: AuthContext) -> None:
    context.session.execute(text("SET LOCAL statement_timeout = '3s'"))
    context.session.execute(text("SET LOCAL lock_timeout = '1s'"))


def owned_row(context: AuthContext) -> WorkspaceSettings | None:
    return context.session.scalar(
        select(WorkspaceSettings).where(
            WorkspaceSettings.tenant_id == context.identity.scope.tenant_id
        )
    )


def projection(context: AuthContext, row: WorkspaceSettings | None) -> WorkspaceResult:
    scope = context.identity.scope
    policy = current_policy(context.session, scope)
    boundaries = BoundaryFacts(
        retention="not_configured"
        if policy is None
        else "source_retention_disabled"
        if policy.completed_source_days is None
        else "source_retention_enabled",
    )
    try:
        if row is not None:
            return ConfiguredWorkspace.model_validate(
                {
                    "tenant_id": row.tenant_id,
                    "display_label": row.display_label,
                    "version": row.version,
                    "updated_at": row.updated_at,
                    "updated_by": row.updated_by,
                    "boundaries": boundaries,
                }
            )
        tenant = context.session.scalar(select(Tenant).where(Tenant.id == scope.tenant_id))
        if tenant is None:
            raise ApiError(503, "workspace_unavailable", "Workspace context is unavailable")
        return InheritedWorkspace(
            tenant_id=scope.tenant_id, display_label=tenant.display_name, boundaries=boundaries
        )
    except ValidationError:
        raise ApiError(503, "workspace_unavailable", "Workspace context is unavailable") from None


def read(context: AuthContext) -> WorkspaceResult:
    deadline(context)
    return projection(context, owned_row(context))


def minimal_context(context: AuthContext) -> WorkspaceContext:
    current = read(context)
    # Public-to-the-tenant context excludes administrator approval metadata.
    return WorkspaceContext(
        tenant_id=current.tenant_id,
        display_label=current.display_label,
        boundaries=current.boundaries,
    )


def update(context: AuthContext, payload: WorkspacePatch, request_id: UUID) -> WorkspaceResult:
    deadline(context)
    # Match existing domain lock order and serialize missing-row first creation.
    lock_tenant(context.session, context.identity.scope, write=True)
    row = owned_row(context)
    current = projection(context, row)
    if payload.version != current.version:
        raise ApiError(
            409, "version_conflict", "The workspace settings changed; refresh and review"
        )
    if payload.display_label == current.display_label:
        return current
    if current.version == 2**31 - 1:
        raise ApiError(409, "version_limit", "Workspace settings require version maintenance")
    if row is None:
        row = WorkspaceSettings(tenant_id=context.identity.scope.tenant_id)
        context.session.add(row)
    row.version = current.version + 1
    row.display_label = payload.display_label
    row.updated_by = context.identity.user.id
    row.updated_at = context.runtime.clock()
    context.session.flush()
    append_audit(
        context.session,
        context.identity.scope,
        actor=AuditActor(actor_type="user", user_id=context.identity.user.id),
        action="settings.updated",
        resource_type="workspace_settings",
        resource_id=context.identity.scope.tenant_id,
        request_id=request_id,
        metadata=AuditMetadata(fields_changed=("display_label",)),
    )
    return projection(context, row)
