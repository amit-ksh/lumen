"""Tenant-admin audit HTTP reads against an owned real PostgreSQL schema."""

import pytest
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.db import transaction
from sqlalchemy import select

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
