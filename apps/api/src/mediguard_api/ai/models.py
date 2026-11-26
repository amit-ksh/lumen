from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mediguard_api.db import Base

REASONS = (
    "disabled",
    "invalid_configuration",
    "timeout",
    "rate_limited",
    "unavailable",
    "invalid_output",
    "blocked",
    "too_large",
    "unsupported_claim",
    "stale_evidence",
    "superseded",
    "expired",
    "lease_lost",
)


class AiAssistanceJob(Base):
    """Queue and cache for asynchronous assistance (ADR-0063); derived data, expires in 24 h.

    `request_facts` is the minimized evidence a worker needs and is NULL in every terminal state.
    `candidate` is the validated Candidate only, never raw model output.
    """

    __tablename__ = "ai_assistance_jobs"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "facts_sha256",
            "provider",
            "model",
            "policy_version",
            name="uq_ai_assistance_jobs_cache_key",
        ),
        Index("ix_ai_assistance_jobs_tenant_state_available", "tenant_id", "state", "available_at"),
        Index("ix_ai_assistance_jobs_tenant_incident", "tenant_id", "incident_id"),
        CheckConstraint(
            "state IN ('pending','running','succeeded','rejected','failed')", name="state"
        ),
        CheckConstraint(
            "reason IS NULL OR reason IN (" + ",".join(f"'{item}'" for item in REASONS) + ")",
            name="reason",
        ),
        CheckConstraint(
            "incident_kind IN ('network','sensor','manual','signal')", name="incident_kind"
        ),
        CheckConstraint("facts_sha256 ~ '^[a-f0-9]{64}$'", name="digest_format"),
        CheckConstraint("attempts BETWEEN 0 AND 2", name="attempts_bound"),
        CheckConstraint(
            "(candidate IS NOT NULL) = (state = 'succeeded')", name="candidate_only_when_succeeded"
        ),
        CheckConstraint(
            "request_facts IS NULL OR state IN ('pending','running')",
            name="facts_cleared_when_terminal",
        ),
        CheckConstraint(
            "state <> 'running' OR (lease_token IS NOT NULL AND lease_until IS NOT NULL)",
            name="running_has_lease",
        ),
        CheckConstraint("expires_at > created_at", name="expiry_order"),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    incident_kind: Mapped[str] = mapped_column(String(16))
    incident_id: Mapped[UUID]
    facts_sha256: Mapped[str] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(96))
    policy_version: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(String(32))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    lease_token: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    request_facts: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    candidate: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    model_version: Mapped[str | None] = mapped_column(String(96))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
