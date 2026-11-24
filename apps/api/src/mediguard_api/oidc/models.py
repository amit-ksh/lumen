from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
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
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base


class TenantOidcProvider(Base):
    """A lab OIDC provider. The client secret is only a secret reference (ADR-0054)."""

    __tablename__ = "tenant_oidc_providers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_tenant_oidc_providers_tenant_id_id"),
        UniqueConstraint("tenant_id", "issuer", name="uq_tenant_oidc_providers_tenant_issuer"),
        UniqueConstraint("tenant_id", "name", name="uq_tenant_oidc_providers_tenant_name"),
        CheckConstraint("length(trim(name)) BETWEEN 1 AND 80", name="name_length"),
        CheckConstraint("length(issuer) BETWEEN 8 AND 512", name="issuer_length"),
        CheckConstraint("length(client_id) BETWEEN 1 AND 256", name="client_id_length"),
        CheckConstraint("length(client_secret_ref) BETWEEN 5 AND 512", name="secret_ref_length"),
        CheckConstraint("cardinality(allowed_domains) <= 20", name="domain_count"),
        CheckConstraint("jsonb_typeof(role_mapping) = 'object'", name="role_mapping_type"),
        CheckConstraint("version >= 1", name="version_positive"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(80))
    issuer: Mapped[str] = mapped_column(String(512))
    client_id: Mapped[str] = mapped_column(String(256))
    client_secret_ref: Mapped[str] = mapped_column(String(512))
    allowed_domains: Mapped[list[str]] = mapped_column(ARRAY(String(253)))
    groups_claim: Mapped[str] = mapped_column(String(64), default="groups")
    role_mapping: Mapped[dict[str, str]] = mapped_column(JSONB)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    version: Mapped[int] = mapped_column(Integer, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class UserExternalIdentity(Base):
    """Maps (issuer, subject) to exactly one user of one tenant."""

    __tablename__ = "user_external_identities"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "issuer", "subject", name="uq_user_external_identities_tenant_subject"
        ),
        UniqueConstraint(
            "tenant_id", "provider_id", "user_id", name="uq_user_external_identities_one_per_user"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["users.tenant_id", "users.id"],
            name="fk_user_external_identities_tenant_user",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "provider_id"],
            ["tenant_oidc_providers.tenant_id", "tenant_oidc_providers.id"],
            name="fk_user_external_identities_tenant_provider",
            ondelete="RESTRICT",
        ),
        CheckConstraint("length(subject) BETWEEN 1 AND 255", name="subject_length"),
        Index("ix_user_external_identities_user", "tenant_id", "user_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    user_id: Mapped[UUID] = mapped_column()
    provider_id: Mapped[UUID] = mapped_column()
    issuer: Mapped[str] = mapped_column(String(512))
    subject: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
