"""Tenant-admin audit HTTP reads against an owned real PostgreSQL schema."""

from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import (
    ZERO_HASH,
    AuditAction,
    AuditActor,
    ResourceType,
    append_audit,
    hash_entry,
)
from mediguard_api.db import transaction
from mediguard_api.retention.models import RetentionPolicyRevision
from mediguard_api.tenancy.repository import TenantScope
from sqlalchemy import delete, select

from tests.integration.auth_support import AuthEnvironment, signin

pytestmark = pytest.mark.postgres


def test_MG056_admin_reads_owned_redacted_events_and_verifies_without_append(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    signin(env)
    with transaction(env.engine) as session:
        head = session.get(AuditHead, env.scope.tenant_id)
        before = (head.last_sequence, head.last_hash)
    response = env.client.get("/api/v1/audit-events", params={"limit": 2})
    assert response.status_code == 200
    page = response.json()
    assert len(page["items"]) == 2 and page["next_cursor"]
    assert all(row["tenant_id"] == str(env.scope.tenant_id) for row in page["items"])
    assert [int(row["sequence"]) for row in page["items"]] == [before[0], before[0] - 1]
    for row in page["items"]:
        detail = env.client.get("/api/v1/audit-events/" + row["id"])
        assert detail.status_code == 200 and detail.json() == row
        assert set(row["metadata"]) == {"outcome", "fields_changed", "reason_code"}
    checked = env.client.get("/api/v1/audit/verify")
    assert checked.status_code == 200
    result = checked.json()
    assert result["status"] == "verified" and result["failure_code"] is None
    assert result["head_sequence"] == str(before[0])
    assert result["head_hash"] == before[1] and result["checked_count"] == before[0]
    assert result["assurance"] == "local_chain_only"
    assert env.passphrase not in response.text and env.encoded not in response.text
    assert response.headers["cache-control"] == checked.headers["cache-control"] == "no-store"
    with transaction(env.engine) as session:
        head = session.get(AuditHead, env.scope.tenant_id)
        assert (head.last_sequence, head.last_hash) == before
        assert (
            session.scalar(
                select(AuditEvent.id).where(
                    AuditEvent.tenant_id == env.scope.tenant_id,
                    AuditEvent.action == "audit.verified",
                )
            )
            is None
        )


def resequence_clocks(env: AuthEnvironment, clocks: list[datetime]) -> list[tuple[int, str]]:
    """Set synthetic event clocks and rebuild the owned fixture's coherent chain."""
    with transaction(env.engine) as session:
        rows = list(
            session.scalars(
                select(AuditEvent)
                .where(AuditEvent.tenant_id == env.scope.tenant_id)
                .order_by(AuditEvent.sequence)
            )
        )
        assert len(rows) == len(clocks)
        previous = ZERO_HASH
        for row, clock in zip(rows, clocks, strict=True):
            row.occurred_at = clock
            row.previous_hash = previous
            row.entry_hash = previous = hash_entry(row)
        head = session.get(AuditHead, env.scope.tenant_id)
        head.last_hash = previous
        return [(row.sequence, row.entry_hash) for row in rows]


def append_event(
    env: AuthEnvironment,
    scope: TenantScope,
    action: AuditAction,
    resource: ResourceType,
) -> tuple[int, UUID]:
    with transaction(env.engine) as session:
        row = append_audit(
            session,
            scope,
            actor=AuditActor(actor_type="system"),
            action=action,
            resource_type=resource,
            resource_id=uuid4(),
            request_id=uuid4(),
        )
        return row.sequence, row.id


def epoch_response(env: AuthEnvironment, *, limit: int = 10_000) -> dict:
    response = env.client.get(
        "/api/v1/audit/epoch-preview", params={"retention_days": 30, "max_entries": limit}
    )
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    return response.json()


def test_MG066_epoch_stops_at_first_young_entry_and_keeps_only_owned_dependencies(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    signin(env)
    through, _ = append_event(env, env.scope, "retention.started", "retention_run")
    append_event(env, env.scope, "user.updated", "user")
    append_event(env, env.scope, "retention.started", "retention_run")
    append_event(env, env.foreign_scope, "retention.started", "retention_run")
    cutoff = env.clock() - timedelta(days=30)
    clocks = [
        *([cutoff - timedelta(days=1)] * (through - 1)),
        cutoff,
        cutoff + timedelta(microseconds=1),
        cutoff - timedelta(days=2),
    ]
    rows = resequence_clocks(env, clocks)

    result = epoch_response(env)
    assert result["retention_days"] == 30
    assert result["verification"]["tenant_id"] == str(env.scope.tenant_id)
    assert result["verification"]["status"] == "verified"
    assert result["verification"]["head_sequence"] == str(len(rows))
    assert result["verification"]["head_hash"] == rows[-1][1]
    assert result["verification"]["assurance"] == "local_chain_only"
    assert datetime.fromisoformat(result["cutoff"]) == cutoff
    assert result["first_ineligible_sequence"] == str(through + 1)
    prefix = result["prefix"]
    assert prefix["through_sequence"] == str(through)
    assert prefix["through_hash"] == rows[through - 1][1]
    assert datetime.fromisoformat(prefix["latest_occurred_at"]) == cutoff
    assert prefix["dependencies"]["source_retention_events"] == 1
    assert sum(prefix["dependencies"].values()) == 1
    with transaction(env.engine) as session:
        head = session.get(AuditHead, env.scope.tenant_id)
        assert (head.last_sequence, head.last_hash) == rows[-1]
        assert (
            session.scalars(
                select(RetentionPolicyRevision).where(
                    RetentionPolicyRevision.tenant_id == env.scope.tenant_id
                )
            ).all()
            == []
        )

    suffix, suffix_id = append_event(env, env.scope, "user.updated", "user")
    appended = epoch_response(env)
    assert appended["verification"]["head_sequence"] == str(suffix)
    assert appended["prefix"] == prefix
    with transaction(env.engine) as session:
        tail = session.scalar(
            select(AuditEvent).where(
                AuditEvent.tenant_id == env.scope.tenant_id, AuditEvent.id == suffix_id
            )
        )
        tail.details = {"outcome": "synthetic_tamper"}
    invalid = epoch_response(env)
    assert invalid["verification"]["status"] == "invalid"
    assert invalid["verification"]["failure_code"] == "hash_mismatch"
    assert invalid["seal_execution_available"] is False
    assert invalid["prefix"] is None and invalid["first_ineligible_sequence"] is None


def test_MG066_epoch_separates_young_limited_and_empty_history(auth_env: AuthEnvironment) -> None:
    env = auth_env
    signin(env)
    last, _ = append_event(env, env.scope, "user.updated", "user")
    cutoff = env.clock() - timedelta(days=30)
    resequence_clocks(env, [cutoff + timedelta(microseconds=1)] * last)
    young = epoch_response(env)
    assert young["verification"]["status"] == "verified"
    assert young["seal_execution_available"] is False
    assert young["prefix"] is None and young["first_ineligible_sequence"] == "1"
    limited = epoch_response(env, limit=1)
    assert limited["verification"]["status"] == "incomplete"
    assert limited["seal_execution_available"] is False
    assert limited["prefix"] is None and limited["first_ineligible_sequence"] is None

    resequence_clocks(env, [cutoff] * last)
    complete = epoch_response(env)
    assert complete["prefix"]["through_sequence"] == str(last)
    assert complete["prefix"]["through_hash"] == complete["verification"]["head_hash"]
    assert complete["first_ineligible_sequence"] is None
    with transaction(env.engine) as session:
        session.execute(delete(AuditEvent).where(AuditEvent.tenant_id == env.scope.tenant_id))
        head = session.get(AuditHead, env.scope.tenant_id)
        head.last_sequence, head.last_hash = 0, ZERO_HASH
    empty = epoch_response(env)
    assert empty["verification"]["status"] == "verified"
    assert empty["verification"]["head_sequence"] == "0"
    assert empty["seal_execution_available"] is False
    assert empty["prefix"] is None and empty["first_ineligible_sequence"] is None
