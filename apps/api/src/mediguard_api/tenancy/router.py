from fastapi import APIRouter, Request

from mediguard_api.audit.service import AuditActor
from mediguard_api.auth.dependencies import (
    Administrator,
    Authenticated,
    admin_mutation_budget,
    investigation_read_budget,
)
from mediguard_api.auth.router import ERROR_RESPONSES, request_id
from mediguard_api.errors import ApiError
from mediguard_api.tenancy import service
from mediguard_api.tenancy.schemas import TenantPatch, TenantProfile

router = APIRouter(prefix="/api/v1", tags=["tenant"], responses=ERROR_RESPONSES)


def _no_query(request: Request) -> None:
    if request.query_params:
        raise ApiError(422, "invalid_request", "Request could not be validated")


@router.get("/tenant", response_model=TenantProfile)
def tenant_profile(context: Authenticated, request: Request) -> TenantProfile:
    _no_query(request)
    investigation_read_budget(request, context)
    return TenantProfile.from_tenant(service.get_tenant(context.session, context.identity.scope))


@router.patch("/tenant", response_model=TenantProfile)
def update_tenant(payload: TenantPatch, context: Administrator, request: Request) -> TenantProfile:
    _no_query(request)
    admin_mutation_budget(request, context)
    tenant = service.rename_tenant(
        context.session,
        context.identity.scope,
        AuditActor(actor_type="user", user_id=context.identity.user.id),
        payload.display_name,
        request_id(request),
    )
    return TenantProfile.from_tenant(tenant)
