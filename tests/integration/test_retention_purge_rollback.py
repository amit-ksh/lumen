"""Prove deletion and audit share the transaction in every purge phase."""

import pytest
from mediguard_api.retention import purge
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError

from tests.integration.test_retention_approval import records
from tests.integration.test_retention_eligibility import negative_windows as negative_windows
from tests.integration.test_retention_purge import create_run, state
from tests.integration.test_retention_source_guards import domain_snapshot

pytestmark = pytest.mark.postgres


def test_audit_failure_rolls_back_every_phase_then_resumes_same_lease(negative_windows):
    env, _, _ = negative_windows
    engine, scope, clock = env.auth.engine, env.auth.scope, env.auth.clock
    row = create_run(negative_windows)

    def fail(_connection, _cursor, statement, *_args):
        if statement.lstrip().upper().startswith("INSERT INTO AUDIT_EVENTS"):
            raise SQLAlchemyError("synthetic purge audit failure")

    for phase in range(9):
        lease = purge.claim(engine, scope, clock)
        assert isinstance(lease, purge.PurgeLease)
        assert state(env, row.id).phase == phase
        before = domain_snapshot(env)
        event.listen(engine, "before_cursor_execute", fail)
        try:
            with pytest.raises(SQLAlchemyError, match="synthetic purge audit failure"):
                purge.complete(engine, lease, clock)
        finally:
            event.remove(engine, "before_cursor_execute", fail)
        assert domain_snapshot(env) == before
        purge.complete(engine, lease, clock)
        assert state(env, row.id).phase == phase + 1

    assert state(env, row.id).state == "done"
    assert len(records(env, "retention.progress")) == 8
    assert len(records(env, "retention.completed")) == 1
