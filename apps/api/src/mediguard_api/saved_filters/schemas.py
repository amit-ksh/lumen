import unicodedata
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BeforeValidator, ConfigDict, Field

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.events.schemas import EventFilters
from mediguard_api.investigations.schemas import AlertFilters, IncidentFilters

Resource = Literal["events", "alerts", "incidents"]
Version = Annotated[int, Field(strict=True, ge=1, le=2**31 - 1)]


def name_text(value: object) -> object:
    if not isinstance(value, str):
        return value
    value.encode("utf-8")
    if any(unicodedata.category(char) in {"Cc", "Zl", "Zp"} for char in value):
        raise ValueError("Use a single-line readable name")
    return unicodedata.normalize("NFC", value).strip()


Name = Annotated[str, BeforeValidator(name_text), Field(min_length=1, max_length=64)]


class EventSelection(RequestContract):
    resource: Literal["events"]
    filters: EventFilters


class AlertSelection(RequestContract):
    resource: Literal["alerts"]
    filters: AlertFilters


class IncidentSelection(RequestContract):
    resource: Literal["incidents"]
    filters: IncidentFilters


Selection = Annotated[
    EventSelection | AlertSelection | IncidentSelection, Field(discriminator="resource")
]


class SavedFilterCreate(RequestContract):
    name: Name
    selection: Selection


class SavedFilterPatch(SavedFilterCreate):
    version: Version


class SavedFilterDelete(RequestContract):
    version: Version


class SavedFilterQuery(RequestContract):
    resource: Resource


class SavedFilterView(SavedFilterCreate):
    model_config = ConfigDict(frozen=True, json_schema_serialization_defaults_required=True)
    id: UUID
    tenant_id: UUID
    owner_id: UUID
    schema_version: Literal[1]
    version: Version
    created_at: AwareDatetime
    updated_at: AwareDatetime


class SavedFilterList(RequestContract):
    model_config = ConfigDict(frozen=True)
    items: tuple[SavedFilterView, ...] = Field(max_length=50)


class SavedFilterDeleted(RequestContract):
    model_config = ConfigDict(frozen=True)
    id: UUID
    tenant_id: UUID
    owner_id: UUID
    resource: Resource
    deleted_version: Version
