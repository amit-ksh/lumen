"""A database commit failure leaves both the fence and its audit absent."""

from uuid import uuid4

import pytest
from mediguard_api.audit.models import AuditEvent
from mediguard_api.db import transaction
from mediguard_api.retention import service
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from tests.integration.auth_support import signin
from tests.integration.test_retention_approval import approve, authorized, request
from tests.integration.test_retention_eligibility import mature_source as mature_source
from tests.integration.test_retention_source_guards import domain_snapshot
from tests.integration.test_retention_storage import source_storage as source_storage

pytestmark = pytest.mark.postgres


def test_database_commit_failure_rolls_back_flushed_fence_and_audit(mature_source):
    env, source, _ = mature_source
    signin(env.auth)
    intent = request(source)
    assert intent.operation_id != intent.source_session_id
    request_id = uuid4()
    with transaction(env.auth.engine) as session:
        # This test-owned constraint rejects approval only when PostgreSQL commits.
        session.execute(
            text(
                "ALTER TABLE retention_runs ADD CONSTRAINT synthetic_commit_failure "
                "FOREIGN KEY (tenant_id, source_session_id) REFERENCES retention_runs "
                "(tenant_id, id) DEFERRABLE INITIALLY DEFERRED"
            )
        )
    before = domain_snapshot(env)
    with pytest.raises(IntegrityError) as failure, authorized(env) as writer:
        assert service.approve_run(writer, intent, request_id).id == intent.operation_id
        assert (
            writer.session.scalar(
                select(AuditEvent.id).where(
                    AuditEvent.tenant_id == env.auth.scope.tenant_id,
                    AuditEvent.request_id == request_id,
                    AuditEvent.action == "retention.started",
                )
            )
            is not None
        )
    assert failure.value.orig.sqlstate == "23503"
    assert failure.value.orig.diag.constraint_name == "synthetic_commit_failure"
    assert domain_snapshot(env) == before
    assert len(env.auth.client.get("/api/v1/events").json()["items"]) == 1
    with transaction(env.auth.engine) as session:
        session.execute(text("ALTER TABLE retention_runs DROP CONSTRAINT synthetic_commit_failure"))
    assert approve(env, intent).id == intent.operation_id
