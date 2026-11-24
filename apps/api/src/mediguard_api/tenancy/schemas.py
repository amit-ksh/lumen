from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, field_validator

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.tenancy.models import Tenant
from mediguard_api.workspace.schemas import RecordLabel


class TenantProfile(BaseModel):
    """The caller's own tenant only; operator fields (events, other tenants) are never exposed."""

    id: UUID
    slug: str
    display_name: str
    lifecycle_state: Literal["active", "suspended"]
    created_at: datetime

    @classmethod
    def from_tenant(cls, tenant: Tenant) -> "TenantProfile":
        return cls(
            id=tenant.id,
            slug=tenant.slug,
            display_name=tenant.display_name,
            lifecycle_state="suspended" if tenant.lifecycle_state == "suspended" else "active",
            created_at=tenant.created_at,
        )


class TenantPatch(RequestContract):
    display_name: RecordLabel

    @field_validator("display_name")
    @classmethod
    def trimmed(cls, value: str) -> str:
        return value.strip()
