from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from mediguard_contracts.dns import normalize_domain_suffix
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    IPvAnyAddress,
    field_validator,
    model_validator,
)

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.baselines.models import BaselineState, PolicyTransport
from mediguard_api.events.schemas import CounterText
from mediguard_api.inventory.schemas import (
    Address,
    ErasedConfigurationHeader,
    Name,
    Rationale,
    Timestamp,
)


def approved_suffix(value: str) -> str:
    try:
        return normalize_domain_suffix(value)
    except ValueError:
        raise ValueError("Approved domain must be a reserved synthetic suffix") from None


ApprovedSuffix = Annotated[
    str, Field(min_length=1, max_length=253), AfterValidator(approved_suffix)
]


def bounded_connection_limit(value: str) -> str:
    if not 1 <= int(value) <= 2**63 - 1:
        raise ValueError("Connection byte limit is outside the supported range")
    return value


ConnectionByteLimit = Annotated[CounterText, AfterValidator(bounded_connection_limit)]


class PeerPolicy(RequestContract):
    address: Address
    label: Name | None = None
    peer_device_id: UUID | None = None


class ServicePolicy(RequestContract):
    peer_address: Address | None = None
    transport: PolicyTransport
    port: int | None = Field(default=None, strict=True, ge=0, le=65535)
    service: (
        Annotated[str, Field(min_length=1, max_length=32, pattern=r"^[a-z0-9][a-z0-9_.+-]*$")]
        | None
    ) = None

    @model_validator(mode="after")
    def port_semantics(self) -> "ServicePolicy":
        if (self.transport in {PolicyTransport.TCP, PolicyTransport.UDP}) != (
            self.port is not None
        ):
            raise ValueError("TCP/UDP requires a port; other protocols have no port")
        return self


class BaselinePublish(RequestContract):
    expected_version: int = Field(strict=True, ge=0, le=2**31 - 2)
    state: BaselineState = BaselineState.ACTIVE
    owner_user_id: UUID | None = None
    rationale: Rationale
    effective_from: Timestamp | None = None
    effective_until: Timestamp | None = None
    peers: list[PeerPolicy] = Field(max_length=100)
    services: list[ServicePolicy] = Field(max_length=100)
    connection_byte_limit: ConnectionByteLimit | None = None
    # Optional so older clients keep working: when omitted, the previous revision's approved
    # domains carry forward unchanged (ADR-0047). An explicit list replaces them.
    approved_domains: list[ApprovedSuffix] | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def snapshot(self) -> "BaselinePublish":
        if self.approved_domains is not None and len(set(self.approved_domains)) != len(
            self.approved_domains
        ):
            raise ValueError("Duplicate approved domain")
        if (
            self.effective_until is not None
            and self.effective_from is not None
            and self.effective_until <= self.effective_from
        ):
            raise ValueError("Effective end must follow start")
        addresses = {str(peer.address) for peer in self.peers}
        if len(addresses) != len(self.peers):
            raise ValueError("Duplicate peer address")
        tuples = {
            (
                str(item.peer_address) if item.peer_address else None,
                item.transport,
                item.port,
                item.service,
            )
            for item in self.services
        }
        if len(tuples) != len(self.services):
            raise ValueError("Duplicate service tuple")
        if any(
            item.peer_address is not None and str(item.peer_address) not in addresses
            for item in self.services
        ):
            raise ValueError("Scoped services must reference a peer in this snapshot")
        if self.state is BaselineState.RETIRED and (
            self.peers
            or self.services
            or self.connection_byte_limit is not None
            or self.approved_domains
        ):
            raise ValueError("Retired snapshot must be empty")
        return self


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class BaselineView(View):
    id: UUID
    tenant_id: UUID
    device_id: UUID
    capture_segment_id: UUID
    version: int
    created_at: datetime


class RevisionHeader(View):
    id: UUID
    tenant_id: UUID
    baseline_id: UUID
    version: int
    state: BaselineState
    owner_user_id: UUID
    approved_by_user_id: UUID
    rationale: str
    recorded_at: datetime
    effective_from: datetime
    effective_until: datetime | None
    peer_count: int
    service_count: int
    connection_byte_limit: ConnectionByteLimit | None = None

    @field_validator("connection_byte_limit", mode="before")
    @classmethod
    def exact_connection_limit(cls, value: object) -> object:
        return str(value) if type(value) is int else value


class PeerView(View):
    id: UUID
    address: IPvAnyAddress
    label: str | None
    peer_device_id: UUID | None


class ServiceView(View):
    id: UUID
    peer_address: IPvAnyAddress | None
    transport: PolicyTransport
    port: int | None
    service: str | None


class DomainView(View):
    id: UUID
    suffix: str


class RevisionView(RevisionHeader):
    peers: list[PeerView]
    services: list[ServiceView]
    approved_domains: list[DomainView] = []


class BaselinePage(BaseModel):
    items: list[BaselineView]
    next_cursor: UUID | None


class ErasedBaselineRevision(ErasedConfigurationHeader):
    baseline_id: UUID
    owner_user_id: UUID
    approved_by_user_id: UUID


class RevisionPage(BaseModel):
    items: list[RevisionHeader | ErasedBaselineRevision]
    next_version: int | None


class BaselineContext(BaseModel):
    baseline_id: UUID | None
    published_version: int
    status: Literal["active", "not_configured"]
    reason: Literal[
        "active", "missing", "not_yet_effective", "retired", "expired", "inventory_archived"
    ]
    selected: RevisionView | None
