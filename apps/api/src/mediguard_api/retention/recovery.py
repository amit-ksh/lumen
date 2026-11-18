"""Compare a restored database against a trusted retention recovery reference."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import MIGRATION_HEAD
from mediguard_api.retention.models import RetentionRun
from mediguard_api.sources.models import SourceCompletion, SourceSession
from mediguard_api.tenancy.models import Tenant
from mediguard_api.tenancy.repository import TenantScope

TENANT_LIMIT = 100
FENCE_LIMIT = 10_000


class RecoveryBlocked(Exception):
    """A closed failure code for the offline retention recovery check."""


@dataclass(frozen=True)
class RecoveryCoverage:
    tenant_count: int
    fence_count: int


@contextmanager
def snapshot(engine: Engine) -> Iterator[Session]:
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
        with connection.begin(), Session(bind=connection) as session:
            session.execute(text("SET TRANSACTION READ ONLY"))
            session.execute(text("SET LOCAL statement_timeout = '5s'"))
            session.execute(text("SET LOCAL lock_timeout = '1s'"))
            revisions = session.scalars(
                text("SELECT version_num FROM alembic_version LIMIT 2")
            ).all()
            if revisions != [MIGRATION_HEAD]:
                raise RecoveryBlocked("migration_required")
            yield session


def _tenant_ids(session: Session) -> list[UUID]:
    tenants = list(session.scalars(select(Tenant.id).order_by(Tenant.id).limit(TENANT_LIMIT + 1)))
    if len(tenants) > TENANT_LIMIT:
        raise RecoveryBlocked("tenant_limit")
    return tenants


def _head(session: Session, tenant: UUID) -> AuditHead:
    if not verify_chain(session, TenantScope(tenant), read_only_snapshot=True).valid:
        raise RecoveryBlocked("audit_verification_failed")
    head = session.get(AuditHead, tenant)
    assert head is not None
    return head


def _check_prefix(reference: Session, current: AuditHead, restored: AuditHead) -> None:
    prefix_hash: str | None
    if restored.last_sequence > current.last_sequence:
        raise RecoveryBlocked("audit_lineage_mismatch")
    if restored.last_sequence == current.last_sequence:
        prefix_hash = current.last_hash
    elif restored.last_sequence == 0:
        prefix_hash = "0" * 64
    else:
        prefix_hash = reference.scalar(
            select(AuditEvent.entry_hash).where(
                AuditEvent.tenant_id == restored.tenant_id,
                AuditEvent.sequence == restored.last_sequence,
            )
        )
    if prefix_hash != restored.last_hash:
        raise RecoveryBlocked("audit_lineage_mismatch")


def _fences(session: Session, tenant: UUID) -> dict[UUID, tuple[object, ...]]:
    rows = session.execute(
        select(
            RetentionRun.id,
            RetentionRun.source_session_id,
            RetentionRun.completion_id,
            SourceSession.sensor_id,
            SourceSession.fixture_id,
            SourceSession.simulation_run_id,
            SourceSession.manifest_sha256,
            SourceSession.content_sha256,
            SourceSession.capture_segment_id,
            SourceCompletion.facts_sha256,
            RetentionRun.policy_version,
            RetentionRun.retention_days,
            RetentionRun.approved_by,
            RetentionRun.source_ready_at,
            RetentionRun.eligible_after,
            RetentionRun.fenced_at,
        )
        .select_from(RetentionRun)
        .outerjoin(
            SourceSession,
            (SourceSession.tenant_id == RetentionRun.tenant_id)
            & (SourceSession.id == RetentionRun.source_session_id),
        )
        .outerjoin(
            SourceCompletion,
            (SourceCompletion.tenant_id == RetentionRun.tenant_id)
            & (SourceCompletion.source_session_id == RetentionRun.source_session_id)
            & (SourceCompletion.id == RetentionRun.completion_id),
        )
        .where(RetentionRun.tenant_id == tenant)
        .order_by(RetentionRun.id)
        .limit(FENCE_LIMIT + 1)
    ).all()
    if len(rows) > FENCE_LIMIT:
        raise RecoveryBlocked("fence_limit")
    if any(row.sensor_id is None or row.facts_sha256 is None for row in rows):
        raise RecoveryBlocked("retention_fence_mismatch")
    starts = session.execute(
        select(AuditEvent.resource_id, AuditEvent.user_actor_id)
        .where(
            AuditEvent.tenant_id == tenant,
            AuditEvent.action == "retention.started",
            AuditEvent.resource_type == "retention_run",
            AuditEvent.actor_type == "user",
        )
        .limit(FENCE_LIMIT + 1)
    ).all()
    fences = {row.id: tuple(row) for row in rows}
    if len(starts) != len(fences) or {run_id: actor for run_id, actor in starts} != {
        row.id: row.approved_by for row in rows
    }:
        raise RecoveryBlocked("approval_coverage_mismatch")
    return fences


def check_coverage(reference: Session, candidate: Session) -> RecoveryCoverage:
    """Compare two read-only restore snapshots while both runtimes are quiesced."""
    tenants = _tenant_ids(reference)
    if not tenants or _tenant_ids(candidate) != tenants:
        raise RecoveryBlocked("tenant_coverage_mismatch")
    fence_count = 0
    for tenant in tenants:
        current = _head(reference, tenant)
        prior = _head(candidate, tenant)
        _check_prefix(reference, current, prior)
        expected, found = _fences(reference, tenant), _fences(candidate, tenant)
        if expected.keys() - found.keys():
            raise RecoveryBlocked("missing_retention_fence")
        if expected != found:
            raise RecoveryBlocked("retention_fence_mismatch")
        fence_count += len(found)
    return RecoveryCoverage(len(tenants), fence_count)
