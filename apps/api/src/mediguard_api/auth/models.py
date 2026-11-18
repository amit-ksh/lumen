from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class Role(StrEnum):
    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_users_tenant_id_id"),
        UniqueConstraint("tenant_id", "username", name="uq_users_tenant_username"),
        CheckConstraint(
            "username = lower(username) AND username ~ '^[a-z0-9][a-z0-9_.@+-]{0,253}$'",
            name="username_format",
        ),
        CheckConstraint("password_hash LIKE '$argon2id$%'", name="password_hash_format"),
        CheckConstraint("length(trim(display_name)) BETWEEN 1 AND 100", name="display_name_length"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), index=True
    )
    username: Mapped[str] = mapped_column(String(254))
    display_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(512))
    role: Mapped[Role] = mapped_column(
        Enum(
            Role,
            native_enum=False,
            create_constraint=True,
            values_callable=lambda cls: [item.value for item in cls],
            name="user_role",
        )
    )
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BrowserSession(Base):
    __tablename__ = "browser_sessions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_browser_sessions_tenant_id_id"),
        UniqueConstraint("tenant_id", "token_hash", name="uq_browser_sessions_tenant_token"),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_browser_sessions_tenant_user",
            ondelete="RESTRICT",
        ),
        CheckConstraint("token_hash ~ '^[a-f0-9]{64}$'", name="token_hash_format"),
        CheckConstraint("user_version >= 1", name="user_version_positive"),
        CheckConstraint(
            "expires_at > created_at AND authenticated_at <= created_at", name="time_order"
        ),
        Index("ix_browser_sessions_tenant_user", "tenant_id", "user_id", "created_at"),
        Index("ix_browser_sessions_expiry", "expires_at"),
        Index(
            "ix_browser_sessions_retention",
            "tenant_id",
            text("greatest(expires_at, revoked_at)"),
            "id",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    user_id: Mapped[UUID] = mapped_column()
    token_hash: Mapped[str] = mapped_column(String(64))
    user_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    authenticated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthRateBucket(Base):
    """Global infrastructure control; HMAC-only routing labels, never identity records."""

    __tablename__ = "auth_rate_buckets"
    __table_args__ = (
        CheckConstraint("key_hash ~ '^[a-f0-9]{64}$'", name="key_hash_format"),
        CheckConstraint("attempts >= 1", name="attempts_positive"),
        Index("ix_auth_rate_buckets_expiry", "expires_at"),
    )
    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
