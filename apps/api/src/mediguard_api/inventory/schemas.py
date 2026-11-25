from datetime import UTC, datetime
from ipaddress import IPv4Address, IPv6Address
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    IPvAnyAddress,
    StringConstraints,
    model_validator,
)

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.inventory.models import (
    Device,
    DeviceProfile,
    IdentityConfidence,
    MappingState,
    SegmentChange,
)


def readable(value: str) -> str:
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise ValueError("Text must be valid Unicode") from None
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("Text must contain readable characters")
    return value


Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
    AfterValidator(readable),
]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=500), AfterValidator(readable)
]
Rationale = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=10, max_length=500),
    AfterValidator(readable),
]
Version = Annotated[int, Field(strict=True, ge=1, le=2**31 - 2)]


def iso_time(value: object) -> object:
    if not isinstance(value, (str, datetime)):
        raise ValueError("Use a timezone-aware ISO-8601 timestamp")
    return value


Timestamp = Annotated[
    AwareDatetime, BeforeValidator(iso_time), AfterValidator(lambda value: value.astimezone(UTC))
]


def host_address(value: IPvAnyAddress) -> IPvAnyAddress:
    if getattr(value, "scope_id", None):
        raise ValueError("IPv6 zones are not supported")
    return value


def ip_input(value: object) -> object:
    if not isinstance(value, (str, IPv4Address, IPv6Address)):
        raise ValueError("Use a host IP address string")
    return value


Address = Annotated[IPvAnyAddress, BeforeValidator(ip_input), AfterValidator(host_address)]


class SegmentCreate(RequestContract):
    slug: str = Field(min_length=2, max_length=63, pattern=r"^[a-z][a-z0-9-]*$")
    name: Name
    capture_scope: Rationale
    description: Description = ""


class SegmentPatch(RequestContract):
    version: Version
    name: Name | None = None
    description: Description | None = None
    capture_scope: Rationale | None = None

    @model_validator(mode="after")
    def changed_fields(self) -> "SegmentPatch":
        fields = self.model_fields_set - {"version"}
        if not fields or any(getattr(self, field) is None for field in fields):
            raise ValueError("Supply at least one non-null segment change")
        return self


class SegmentArchive(RequestContract):
    version: Version
    rationale: Rationale


class SegmentRestore(RequestContract):
    version: Version
    rationale: Rationale


class DeviceCreate(RequestContract):
    asset_tag: str = Field(min_length=2, max_length=64, pattern=r"^[A-Z0-9][A-Z0-9_-]*$")
    name: Name
    profile: DeviceProfile
    description: Description = ""


class DevicePatch(RequestContract):
    version: Version
    name: Name | None = None
    profile: DeviceProfile | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def changed_fields(self) -> "DevicePatch":
        fields = self.model_fields_set - {"version"}
        if not fields or any(getattr(self, field) is None for field in fields):
            raise ValueError("Supply at least one non-null inventory change")
        return self


class DeviceArchive(RequestContract):
    version: Version
    rationale: Rationale


class MappingFields(RequestContract):
    address: Address
    identity_confidence: IdentityConfidence
    effective_from: Timestamp | None = None
    effective_until: Timestamp | None = None
    rationale: Rationale

    @model_validator(mode="after")
    def interval(self) -> "MappingFields":
        if (
            self.effective_until is not None
            and self.effective_from is not None
            and self.effective_until <= self.effective_from
        ):
            raise ValueError("Effective end must follow its start")
        return self


class MappingCreate(MappingFields):
    device_id: UUID
    capture_segment_id: UUID


class MappingPublish(MappingFields):
    version: Version
    state: MappingState


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SegmentView(View):
    id: UUID
    tenant_id: UUID
    slug: str
    name: str
    capture_scope: str
    description: str
    version: int
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    archive_reason: str | None


class SegmentRevisionView(View):
    id: UUID
    tenant_id: UUID
    segment_id: UUID
    version: int
    change: SegmentChange
    name: str
    description: str
    capture_scope: str
    archived: bool
    rationale: str | None
    actor_user_id: UUID | None
    effective_from: datetime
    recorded_at: datetime


class SegmentRevisionPage(BaseModel):
    items: list[SegmentRevisionView]
    next_version: int | None


class DeviceView(View):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    tenant_id: UUID
    asset_tag: str
    name: str
    profile: DeviceProfile
    description: str
    version: int
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    archive_reason: str | None


class ErasedDeviceView(View):
    model_config = ConfigDict(
        from_attributes=True, extra="forbid", json_schema_serialization_defaults_required=True
    )

    state: Literal["erased"] = "erased"
    id: UUID
    tenant_id: UUID
    version: int
    created_at: AwareDatetime
    updated_at: AwareDatetime
    archived_at: AwareDatetime
    erasure_id: UUID | None


DeviceInventoryView = DeviceView | ErasedDeviceView


def device_view(row: Device, *, show_receipt: bool) -> DeviceInventoryView:
    if row.erasure_id is None:
        return DeviceView.model_validate(row)
    value = ErasedDeviceView.model_validate(row)
    return value if show_receipt else value.model_copy(update={"erasure_id": None})


class RevisionView(View):
    id: UUID
    tenant_id: UUID
    mapping_id: UUID
    version: int
    address: IPvAnyAddress
    identity_confidence: IdentityConfidence
    state: MappingState
    effective_from: datetime
    effective_until: datetime | None
    rationale: str
    actor_user_id: UUID
    recorded_at: datetime


class ErasedConfigurationHeader(View):
    id: UUID
    tenant_id: UUID
    version: int
    state: Literal["active", "retired"]
    recorded_at: AwareDatetime
    effective_from: AwareDatetime
    effective_until: AwareDatetime | None
    erasure_id: UUID | None

    @classmethod
    def history_view(cls, row: object, show_receipt: bool) -> Self:
        value = cls.model_validate(row)
        return value if show_receipt else value.model_copy(update={"erasure_id": None})


class ErasedMappingRevision(ErasedConfigurationHeader):
    mapping_id: UUID
    actor_user_id: UUID


class MappingView(View):
    id: UUID
    tenant_id: UUID
    device_id: UUID
    capture_segment_id: UUID
    version: int
    created_at: datetime


class SegmentPage(BaseModel):
    items: list[SegmentView]
    next_cursor: UUID | None


class DevicePage(BaseModel):
    items: list[DeviceInventoryView]
    next_cursor: UUID | None


class MappingPage(BaseModel):
    items: list[MappingView]
    next_cursor: UUID | None


class RevisionPage(BaseModel):
    items: list[RevisionView | ErasedMappingRevision]
    next_version: int | None
