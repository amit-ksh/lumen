"""Exercise the approved configuration policy and its downgrade guard."""

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.retention.models import RetentionPolicyRevision
from sqlalchemy import inspect, select, text, update
from sqlalchemy.exc import OperationalError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_retention_api import POLICY
from tests.integration.test_retention_storage import policy_values

pytestmark = pytest.mark.postgres
PREVIOUS = "0037_positive_erasure_chunks"
FIELD = "configuration_revision_days"


def patch(env, headers, version, **periods):
    return env.client.patch(
        POLICY,
        headers=headers,
        json={"version": version, "rationale": "Reviewed synthetic revision period", **periods},
    )


def test_configuration_policy_preserves_other_periods_and_requires_scoped_approval(auth_env):
    env = auth_env
    for role in ("viewer", "analyst"):
        headers = mutation_headers(signin(env, role))
        assert patch(env, headers, 0, **{FIELD: 30}).status_code == 403
    headers = mutation_headers(signin(env))
    assert patch(env, {}, 0, **{FIELD: 30}).status_code == 403
    for invalid in (0, 3651, True, 1.5, "30"):
        assert patch(env, headers, 0, **{FIELD: invalid}).status_code == 422
    before = patch(env, headers, 0, completed_source_days=31, positive_evidence_days=93)
    assert before.status_code == 200, before.text
    assert before.json()[FIELD] is None
    approved = patch(env, headers, 1, **{FIELD: 3650})
    assert approved.status_code == 200, approved.text
    assert approved.json() == {**before.json(), "version": 2, FIELD: 3650}
    assert patch(env, headers, 1, **{FIELD: None}).status_code == 409
    assert patch(env, headers, 2, **{FIELD: 3650}).json() == approved.json()
    later = patch(env, headers, 2, expired_session_days=17)
    assert later.status_code == 200 and later.json()[FIELD] == 3650
    disabled = patch(env, headers, 3, **{FIELD: None})
    assert disabled.status_code == 200 and disabled.json()[FIELD] is None
    assert env.client.get(POLICY).json() == disabled.json()

    signin(env, "foreign", tenant="lab-b")
    assert env.client.get(POLICY).json()["version"] == 0
    assert env.client.get(POLICY).json()[FIELD] is None

    with transaction(env.engine) as session:
        audits = session.scalars(
            select(AuditEvent)
            .where(
                AuditEvent.tenant_id == env.scope.tenant_id,
                AuditEvent.action == "retention.policy_updated",
            )
            .order_by(AuditEvent.sequence)
        ).all()
        assert [item.details["fields_changed"] for item in audits] == [
            ["version", "completed_source_days", "positive_evidence_days"],
            ["version", FIELD],
            ["version", "expired_session_days"],
            ["version", FIELD],
        ]
        assert all(item.user_actor_id == env.ids["admin"] for item in audits)
        assert verify_chain(session, env.scope).valid


def test_configuration_period_migration_preserves_policy_and_protects_approval_history(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    existing = patch(env, headers, 0, revoked_credential_days=12, positive_evidence_days=28)
    assert existing.status_code == 200 and existing.json()[FIELD] is None
    preserved = text(
        "SELECT tenant_id, version, approved_at, approved_by, rationale, "
        "revoked_credential_days, positive_evidence_days "
        "FROM retention_policy_revisions ORDER BY tenant_id, version"
    )
    with env.engine.begin() as connection:
        before = connection.execute(preserved).all()
        command.downgrade(migration_config(connection), PREVIOUS)
        assert FIELD not in {
            col["name"] for col in inspect(connection).get_columns("retention_policy_revisions")
        }
        assert connection.execute(preserved).all() == before
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        assert connection.execute(preserved).all() == before
    assert env.client.get(POLICY).json() == existing.json()
    assert patch(env, headers, 1, **{FIELD: 1}).status_code == 200
    assert patch(env, headers, 2, **{FIELD: None}).status_code == 200
    # The second attempt tests the audit guard even when policy rows have lost the value.
    for _ in range(2):
        with pytest.raises(RuntimeError, match="Configuration retention history"):
            with env.engine.begin() as connection:
                command.downgrade(migration_config(connection), PREVIOUS)
        with transaction(env.engine) as session:
            assert session.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
            session.execute(
                update(RetentionPolicyRevision)
                .where(RetentionPolicyRevision.tenant_id == env.scope.tenant_id)
                .values(configuration_revision_days=None)
            )


def test_configuration_policy_downgrade_refuses_an_inflight_approval(auth_env):
    env = auth_env
    with transaction(env.engine) as writer:
        writer.add(RetentionPolicyRevision(**policy_values(env, configuration_revision_days=1)))
        writer.flush()
        with pytest.raises(OperationalError) as error:
            with env.engine.begin() as connection:
                command.downgrade(migration_config(connection), PREVIOUS)
        assert error.value.orig.sqlstate == "55P03"
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        command.check(migration_config(connection))
