import unicodedata
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.inventory.schemas import Name, readable


def nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("Workspace label must contain readable text")
    return value


def no_controls(value: str) -> str:
    if any(unicodedata.category(char) == "Cc" for char in value):
        raise ValueError("Workspace label must not contain control characters")
    return value


RecordLabel = Annotated[
    str,
    Field(min_length=1, max_length=100),
    AfterValidator(readable),
    AfterValidator(nonblank),
    AfterValidator(no_controls),
]


class WorkspaceView(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, json_schema_serialization_defaults_required=True
    )


class BoundaryFacts(WorkspaceView):
    data_mode: Literal["synthetic_metadata_only"] = "synthetic_metadata_only"
    external_ai: Literal["disabled_pending_review"] = "disabled_pending_review"
    source_registration: Literal["reviewed_fixtures_only"] = "reviewed_fixtures_only"
    dns_sni: Literal["unavailable_pending_boundary_review"] = "unavailable_pending_boundary_review"
    theme: Literal["light"] = "light"
    retention: Literal[
        "not_configured", "source_retention_disabled", "source_retention_enabled"
    ] = "not_configured"


class WorkspaceContext(WorkspaceView):
    tenant_id: UUID
    display_label: RecordLabel
    boundaries: BoundaryFacts = Field(default_factory=BoundaryFacts)


class InheritedWorkspace(WorkspaceContext):
    origin: Literal["tenant_registration"] = "tenant_registration"
    version: Literal[0] = 0
    updated_by: None = None
    updated_at: None = None


class ConfiguredWorkspace(WorkspaceContext):
    origin: Literal["administrator_override"] = "administrator_override"
    version: int = Field(strict=True, ge=1, le=2**31 - 1)
    updated_by: UUID
    updated_at: AwareDatetime


WorkspaceResult = Annotated[InheritedWorkspace | ConfiguredWorkspace, Field(discriminator="origin")]


class WorkspacePatch(RequestContract):
    version: int = Field(strict=True, ge=0, le=2**31 - 1)
    display_label: Annotated[Name, AfterValidator(no_controls)]
