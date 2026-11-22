"""Positive evidence retention policy authority and migration preservation."""

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.ingestion.models import NetworkEvent
from mediguard_api.retention.models import RetentionPolicyRevision, RetentionRun
from sqlalchemy import func, inspect, select, text, update
from sqlalchemy.exc import OperationalError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_retention_eligibility import completed_reviewed_source
from tests.integration.test_retention_storage import policy_values

pytestmark = pytest.mark.postgres

POLICY = "/api/v1/retention-policy"
FIELD = "positive_evidence_days"
PREVIOUS = "0032_connection_volume_rule"
RATIONALE = "Reviewed synthetic positive evidence retention"


def patch(env, headers, version, **periods):
    return env.client.patch(
        POLICY,
        headers=headers,
        json={"version": version, "rationale": RATIONALE, **periods},
    )


def test_positive_period_has_independent_admin_policy_and_never_approves_removal(sensor_env):
    env, source, _ = completed_reviewed_source(sensor_env, "failures")
    auth = env.auth
    auth.client.cookies.clear()
    assert auth.client.get(POLICY).status_code == 401
    headers = mutation_headers(signin(auth))
    existing = patch(auth, headers, 0, completed_source_days=30, closed_investigation_days=60)
    assert existing.status_code == 200, existing.text
    assert existing.json()[FIELD] is None
    assert patch(auth, headers, 1, **{FIELD: None}).json() == existing.json()
    for value in (0, 3651, True, "1", 1.5):
        assert patch(auth, headers, 1, **{FIELD: value}).status_code == 422
    assert patch(auth, {}, 1, **{FIELD: 31}).status_code == 403
    assert (
        patch(
            auth, {**headers, "Origin": "https://unapproved.invalid"}, 1, **{FIELD: 31}
        ).status_code
        == 403
    )
    approved = patch(auth, headers, 1, **{FIELD: 3650})
    assert approved.status_code == 200, approved.text
    assert approved.json() == {
        **existing.json(),
        "version": 2,
        FIELD: 3650,
    }
    assert patch(auth, headers, 1, **{FIELD: 1}).status_code == 409
    assert patch(auth, headers, 2, **{FIELD: 3650}).json() == approved.json()
    changed = patch(auth, headers, 2, expired_session_days=7)
    assert changed.status_code == 200, changed.text
    assert changed.json()[FIELD] == 3650
    candidate = auth.client.get(f"/api/v1/retention-candidates/{source['id']}")
    assert candidate.status_code == 200 and candidate.json()["reason"] == "evidence_pinned"
    disabled = patch(auth, headers, 3, **{FIELD: None})
    assert disabled.status_code == 200 and disabled.json()[FIELD] is None
    assert auth.client.get(POLICY).json() == disabled.json()
    with transaction(auth.engine) as session:
        owned = RetentionPolicyRevision.tenant_id == auth.scope.tenant_id
        revisions = session.execute(
            select(RetentionPolicyRevision.version, RetentionPolicyRevision.positive_evidence_days)
            .where(owned)
            .order_by(RetentionPolicyRevision.version)
        ).all()
        assert revisions == [(1, None), (2, 3650), (3, 3650), (4, None)]
        audit = session.scalars(
            select(AuditEvent)
            .where(
                AuditEvent.tenant_id == auth.scope.tenant_id,
                AuditEvent.action == "retention.policy_updated",
            )
            .order_by(AuditEvent.sequence)
        ).all()
        assert [item.details["fields_changed"] for item in audit] == [
            ["version", "completed_source_days", "closed_investigation_days"],
            ["version", FIELD],
            ["version", "expired_session_days"],
            ["version", FIELD],
        ]
        assert all(item.user_actor_id == auth.ids["admin"] for item in audit)
        assert verify_chain(session, auth.scope).valid
        assert session.scalar(select(func.count()).select_from(NetworkEvent)) == 6
        assert session.scalar(select(func.count()).select_from(RetentionRun)) == 0
    for role in ("viewer", "analyst"):
        role_headers = mutation_headers(signin(auth, role))
        assert auth.client.get(POLICY).status_code == 403
        assert patch(auth, role_headers, 4, **{FIELD: 1}).status_code == 403
    signin(auth, "foreign", tenant="lab-b")
    other = auth.client.get(POLICY).json()
    assert other["version"] == 0 and other[FIELD] is None


def test_schema_rollback_preserves_other_policies_and_refuses_evidence_policy_history(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    existing = patch(env, headers, 0, expired_session_days=7)
    assert existing.status_code == 200, existing.text
    assert existing.json()[FIELD] is None
    historical = text(
        "SELECT tenant_id, version, completed_source_days, expired_session_days, "
        "closed_investigation_days, rationale, approved_by, approved_at "
        "FROM retention_policy_revisions ORDER BY tenant_id, version"
    )
    with env.engine.begin() as connection:
        before = connection.execute(historical).all()
        command.downgrade(migration_config(connection), PREVIOUS)
        assert FIELD not in {
            col["name"] for col in inspect(connection).get_columns("retention_policy_revisions")
        }
        assert connection.execute(historical).all() == before
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        assert connection.execute(historical).all() == before
    assert env.client.get(POLICY).json() == existing.json()
    assert patch(env, headers, 1, **{FIELD: 1}).status_code == 200
    assert patch(env, headers, 2, **{FIELD: None}).status_code == 200
    with pytest.raises(RuntimeError, match="Positive evidence retention history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)
    with transaction(env.engine) as session:
        session.execute(
            update(RetentionPolicyRevision)
            .where(RetentionPolicyRevision.tenant_id == env.scope.tenant_id)
            .values(positive_evidence_days=None)
        )
    with pytest.raises(RuntimeError, match="Positive evidence retention history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)
    with env.engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD


def test_downgrade_cannot_race_a_positive_evidence_approval(auth_env):
    env = auth_env
    with transaction(env.engine) as writer:
        writer.add(RetentionPolicyRevision(**policy_values(env, positive_evidence_days=1)))
        writer.flush()
        with pytest.raises(OperationalError) as error:
            with env.engine.begin() as connection:
                command.downgrade(migration_config(connection), PREVIOUS)
        assert error.value.orig.sqlstate == "55P03"
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        assert (
            connection.scalar(
                select(RetentionPolicyRevision.positive_evidence_days).where(
                    RetentionPolicyRevision.tenant_id == env.scope.tenant_id
                )
            )
            == 1
        )
        command.check(migration_config(connection))
