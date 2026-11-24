from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from mediguard_api.auth.schemas import RequestContract
from mediguard_api.oidc.discovery import check_issuer
from mediguard_api.secretstore import SecretError, parse_ref

MappedRole = Literal["analyst", "viewer"]
Domain = Annotated[
    str,
    Field(
        min_length=3,
        max_length=253,
        pattern=r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$",
    ),
]
GroupName = Annotated[str, Field(min_length=1, max_length=128)]
Text = Annotated[str, Field(min_length=1, max_length=80)]


def _issuer(value: str) -> str:
    return check_issuer(value)


def _secret_ref(value: str) -> str:
    try:
        parse_ref(value)
    except SecretError as error:
        raise ValueError(str(error)) from None
    return value


class ProviderFields(RequestContract):
    @field_validator("issuer", check_fields=False)
    @classmethod
    def issuer_is_loopback(cls, value: str) -> str:
        return _issuer(value)

    @field_validator("client_secret_ref", check_fields=False)
    @classmethod
    def secret_ref_parses(cls, value: str) -> str:
        return _secret_ref(value)

    @field_validator("allowed_domains", check_fields=False)
    @classmethod
    def unique_domains(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("Domains must be unique")
        return value


class ProviderCreate(ProviderFields):
    name: Text
    issuer: str = Field(min_length=8, max_length=512)
    client_id: str = Field(min_length=1, max_length=256, pattern=r"^[\x21-\x7e]+$")
    client_secret_ref: str = Field(min_length=5, max_length=512)
    allowed_domains: list[Domain] = Field(min_length=1, max_length=20)
    groups_claim: str = Field(
        default="groups", min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$"
    )
    role_mapping: dict[GroupName, MappedRole] = Field(default_factory=dict, max_length=20)
    enabled: bool = Field(default=True, strict=True)


class ProviderPatch(ProviderFields):
    version: int = Field(strict=True, ge=1, le=2**31 - 1)
    name: Text | None = None
    client_id: str | None = Field(
        default=None, min_length=1, max_length=256, pattern=r"^[\x21-\x7e]+$"
    )
    client_secret_ref: str | None = Field(default=None, min_length=5, max_length=512)
    allowed_domains: list[Domain] | None = Field(default=None, min_length=1, max_length=20)
    groups_claim: str | None = Field(
        default=None, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$"
    )
    role_mapping: dict[GroupName, MappedRole] | None = Field(default=None, max_length=20)
    enabled: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def changed_fields(self) -> "ProviderPatch":
        fields = self.model_fields_set - {"version"}
        if not fields or any(getattr(self, field) is None for field in fields):
            raise ValueError("Supply at least one non-null change")
        return self


class ProviderView(BaseModel):
    id: UUID
    name: str
    issuer: str
    client_id: str
    client_secret_ref: str
    allowed_domains: list[str]
    groups_claim: str
    role_mapping: dict[str, MappedRole]
    enabled: bool
    version: int
    created_at: datetime
    updated_at: datetime


class ProviderPage(BaseModel):
    items: list[ProviderView]


class IdentityCreate(RequestContract):
    user_id: UUID
    subject: str = Field(min_length=1, max_length=255, pattern=r"^[\x21-\x7e]+$")


class IdentityView(BaseModel):
    id: UUID
    provider_id: UUID
    user_id: UUID
    subject: str
    created_at: datetime
    last_login_at: datetime | None


class IdentityPage(BaseModel):
    items: list[IdentityView]


class PublicProvider(BaseModel):
    id: UUID
    name: str


class PublicProviders(BaseModel):
    items: list[PublicProvider]


class OidcStart(RequestContract):
    tenant_slug: str = Field(min_length=2, max_length=63, pattern=r"^[a-z][a-z0-9-]*$")
    provider_id: UUID


class OidcStartView(BaseModel):
    authorization_url: str = Field(max_length=2048)
