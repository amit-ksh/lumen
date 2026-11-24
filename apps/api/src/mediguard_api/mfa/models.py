from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class UserMfaFactor(Base):
    """One TOTP factor per user. The secret is sealed with the F8-resolved MFA key."""

    __tablename__ = "user_mfa_factors"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_user_mfa_factors_tenant_user"),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_user_mfa_factors_tenant_user",
            ondelete="RESTRICT",
        ),
        CheckConstraint("kind = 'totp'", name="kind"),
        CheckConstraint("status IN ('pending','active')", name="status"),
        CheckConstraint(
            "secret_sealed LIKE 'v1.%' OR secret_sealed LIKE 'v2.%'", name="secret_format"
        ),
        CheckConstraint("last_used_step IS NULL OR last_used_step >= 0", name="step_nonnegative"),
        CheckConstraint("(status = 'active') = (confirmed_at IS NOT NULL)", name="confirmed"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    user_id: Mapped[UUID] = mapped_column()
    kind: Mapped[str] = mapped_column(String(8), default="totp")
    status: Mapped[str] = mapped_column(String(8))
    secret_sealed: Mapped[str] = mapped_column(String(512))
    last_used_step: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MfaRecoveryCode(Base):
    """Keyed hash only; the code is shown once at enrollment."""

    __tablename__ = "mfa_recovery_codes"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code_hash", name="uq_mfa_recovery_codes_tenant_hash"),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_mfa_recovery_codes_tenant_user",
            ondelete="RESTRICT",
        ),
        CheckConstraint("code_hash ~ '^[a-f0-9]{64}$'", name="hash_format"),
        Index("ix_mfa_recovery_codes_user", "tenant_id", "user_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    user_id: Mapped[UUID] = mapped_column()
    code_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LoginChallenge(Base):
    """Short-lived, single-use step between a password or IdP step and a session (ADR-0052)."""

    __tablename__ = "login_challenges"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_login_challenges_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_login_challenges_tenant_user",
            ondelete="RESTRICT",
        ),
        CheckConstraint("purpose IN ('mfa','enroll','oidc')", name="purpose"),
        CheckConstraint("token_hash ~ '^[a-f0-9]{64}$'", name="token_hash_format"),
        CheckConstraint("attempts >= 0", name="attempts_nonnegative"),
        CheckConstraint("expires_at > created_at", name="time_order"),
        ForeignKeyConstraint(
            ["tenant_id", "provider_id"],
            ["tenant_oidc_providers.tenant_id", "tenant_oidc_providers.id"],
            name="fk_login_challenges_tenant_provider",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "(purpose = 'oidc' AND provider_id IS NOT NULL AND user_id IS NULL "
            "AND nonce IS NOT NULL AND binding_hash IS NOT NULL) "
            "OR (purpose <> 'oidc' AND provider_id IS NULL AND user_id IS NOT NULL)",
            name="subject",
        ),
        Index("ix_login_challenges_expiry", "expires_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    user_id: Mapped[UUID | None] = mapped_column(nullable=True)
    purpose: Mapped[str] = mapped_column(String(8))
    token_hash: Mapped[str] = mapped_column(String(64))
    provider_id: Mapped[UUID | None] = mapped_column(nullable=True)
    binding_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nonce: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
