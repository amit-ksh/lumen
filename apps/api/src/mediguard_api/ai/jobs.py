"""Tenant-scoped job table operations for asynchronous assistance (ADR-0063).

Every statement filters on ``tenant_id``. ``request_facts`` is the minimized, payload-free
evidence a worker needs; it is cleared in every terminal state. Only a validated Candidate is
ever stored, never raw model output.
"""

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from mediguard_api.ai.models import AiAssistanceJob
from mediguard_api.ai.provider import POLICY
from mediguard_api.ai.schemas import BundleFacts, canonical_facts
from mediguard_api.tenancy.repository import TenantScope

CANDIDATE_SCHEMA_VERSION = 1
EXPIRY = timedelta(hours=24)
MAX_ATTEMPTS = 2
PURGE_CHUNK = 500


@dataclass(frozen=True)
class Identity:
    """Which provider and configured model a cached candidate belongs to."""

    provider: str
    model: str


def policy_version() -> str:
    return hashlib.sha256(
        (POLICY + f"\ncandidate-schema:{CANDIDATE_SCHEMA_VERSION}").encode("utf-8")
    ).hexdigest()


def facts_digest(facts: BundleFacts) -> str:
    return hashlib.sha256(canonical_facts(facts)).hexdigest()


def _key(scope: TenantScope, digest: str, identity: Identity) -> tuple[Any, ...]:
    return (
        AiAssistanceJob.tenant_id == scope.tenant_id,
        AiAssistanceJob.facts_sha256 == digest,
        AiAssistanceJob.provider == identity.provider,
        AiAssistanceJob.model == identity.model,
        AiAssistanceJob.policy_version == policy_version(),
    )


def lookup(
    session: Session, scope: TenantScope, facts: BundleFacts, identity: Identity, now: datetime
) -> AiAssistanceJob | None:
    """The unexpired job for exactly these facts, provider, model and policy, if any."""
    row = session.scalar(select(AiAssistanceJob).where(*_key(scope, facts_digest(facts), identity)))
    if row is not None and row.expires_at <= now:
        return None
    return row


def enqueue(
    session: Session,
    scope: TenantScope,
    kind: str,
    incident_id: UUID,
    facts: BundleFacts,
    identity: Identity,
    now: datetime,
) -> AiAssistanceJob:
    """Idempotently create the job for these facts; older pending digests become superseded."""
    digest = facts_digest(facts)
    session.execute(
        update(AiAssistanceJob)
        .where(
            AiAssistanceJob.tenant_id == scope.tenant_id,
            AiAssistanceJob.incident_id == incident_id,
            AiAssistanceJob.state == "pending",
            AiAssistanceJob.facts_sha256 != digest,
        )
        .values(state="failed", reason="superseded", request_facts=None, updated_at=now)
    )
    existing = session.scalar(
        select(AiAssistanceJob).where(*_key(scope, digest, identity)).with_for_update()
    )
    if existing is not None and existing.expires_at <= now and existing.state != "running":
        session.execute(
            delete(AiAssistanceJob).where(
                AiAssistanceJob.tenant_id == scope.tenant_id, AiAssistanceJob.id == existing.id
            )
        )
        session.expire_all()
    session.execute(
        insert(AiAssistanceJob)
        .values(
            id=uuid4(),
            tenant_id=scope.tenant_id,
            incident_kind=kind,
            incident_id=incident_id,
            facts_sha256=digest,
            provider=identity.provider,
            model=identity.model,
            policy_version=policy_version(),
            state="pending",
            attempts=0,
            available_at=now,
            request_facts=facts.model_dump(mode="json"),
            created_at=now,
            updated_at=now,
            expires_at=now + EXPIRY,
        )
        .on_conflict_do_nothing(constraint="uq_ai_assistance_jobs_cache_key")
    )
    row = session.scalar(select(AiAssistanceJob).where(*_key(scope, digest, identity)))
    assert row is not None
    return row


def purge_expired(session: Session, scope: TenantScope, now: datetime) -> int:
    """Delete one bounded chunk of this tenant's expired, non-running rows."""
    ids = (
        select(AiAssistanceJob.id)
        .where(
            AiAssistanceJob.tenant_id == scope.tenant_id,
            AiAssistanceJob.expires_at <= now,
            AiAssistanceJob.state != "running",
        )
        .order_by(AiAssistanceJob.expires_at)
        .limit(PURGE_CHUNK)
        .with_for_update(skip_locked=True)
    )
    result = session.execute(
        delete(AiAssistanceJob).where(
            AiAssistanceJob.tenant_id == scope.tenant_id, AiAssistanceJob.id.in_(ids)
        )
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


def purge_tenant(session: Session, scope: TenantScope) -> int:
    """Erasure side effect: remove every cached or queued job of this tenant."""
    result = session.execute(
        delete(AiAssistanceJob).where(AiAssistanceJob.tenant_id == scope.tenant_id)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]
