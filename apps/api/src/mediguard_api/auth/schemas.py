from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from mediguard_api.auth.models import Role, User

Username = Annotated[str, Field(min_length=1, max_length=254, pattern=r"^[a-z0-9][a-z0-9_.@+-]*$")]


class RequestContract(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class PasswordRequest(RequestContract):
    password: SecretStr = Field(min_length=1, max_length=512)

    @field_validator("password")
    @classmethod
    def password_text(cls, value: SecretStr) -> SecretStr:
        try:
            value.get_secret_value().encode("utf-8")
        except UnicodeError:
            raise ValueError("Password must be valid Unicode") from None
        return value


class LoginRequest(PasswordRequest):
    tenant_slug: str = Field(min_length=2, max_length=63, pattern=r"^[a-z][a-z0-9-]*$")
    username: Username


class UserCreate(PasswordRequest):
    username: Username
    display_name: str = Field(min_length=1, max_length=100)
    password: SecretStr = Field(min_length=12, max_length=512)
    role: Role

    @field_validator("display_name")
    @classmethod
    def display_text(cls, value: str) -> str:
        try:
            value.encode("utf-8")
        except UnicodeError:
            raise ValueError("Display name must be valid Unicode") from None
        if not value.strip() or any(ord(character) < 32 for character in value):
            raise ValueError("Display name must contain readable text")
        return value.strip()


class UserPatch(RequestContract):
    version: int = Field(strict=True, ge=1, le=2**31 - 1)
    role: Role | None = None
    active: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def changed_fields(self) -> "UserPatch":
        fields = self.model_fields_set - {"version"}
        if not fields or any(getattr(self, field) is None for field in fields):
            raise ValueError("Supply at least one non-null access change")
        return self


class UserView(BaseModel):
    id: UUID
    tenant_id: UUID
    username: str
    display_name: str
    role: Role
    active: bool
    version: int

    @classmethod
    def from_user(cls, user: User) -> "UserView":
        return cls(
            id=user.id,
            tenant_id=user.tenant_id,
            username=user.username,
            display_name=user.display_name,
            role=user.role,
            active=user.active,
            version=user.version,
        )


class SessionView(BaseModel):
    user: UserView
    csrf_token: str = Field(min_length=46, max_length=46, pattern=r"^v1\.[A-Za-z0-9_-]{43}$")
    expires_at: datetime


class UserPage(BaseModel):
    items: list[UserView]
    next_cursor: UUID | None


class OperationResult(BaseModel):
    status: Literal["ok"] = "ok"
