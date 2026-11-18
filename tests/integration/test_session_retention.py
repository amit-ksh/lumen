"""Verify browser-session retention through real HTTP and PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.models import BrowserSession
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.retention.models import RetentionPolicyRevision, SessionRetentionRun
from sqlalchemy import select, text

from tests.conftest import migration_config
from tests.integration.auth_support import COOKIE, mutation_headers, signin

pytestmark = pytest.mark.postgres

POLICY = "/api/v1/retention-policy"
PREVIEW = "/api/v1/retention-sessions"
RUNS = "/api/v1/retention-session-runs"
RATIONALE = "Reviewed synthetic session retention"


def policy(env, headers, version=0, **days):
    response = env.client.patch(
        POLICY, json={"version": version, "rationale": RATIONALE, **days}, headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


def add_sessions(env, expiry, *, count=1, revoked_at=None, foreign=False):
    scope, user = (env.foreign_scope, "foreign") if foreign else (env.scope, "viewer")
    ids = [uuid4() for _ in range(count)]
    with transaction(env.engine) as session:
        session.add_all(
            BrowserSession(
                tenant_id=scope.tenant_id,
                id=identifier,
                user_id=env.ids[user],
                token_hash=identifier.hex * 2,
                user_version=1,
                created_at=expiry - timedelta(hours=1),
                authenticated_at=expiry - timedelta(hours=1),
                expires_at=expiry,
                revoked_at=revoked_at,
            )
            for identifier in ids
        )
    return set(ids)


def test_policy_opt_in_authority_and_existing_callers(auth_env):
    env = auth_env
    assert env.client.get(PREVIEW).status_code == 401
    headers = mutation_headers(signin(env))
    assert env.client.get(PREVIEW).json() == {
        "tenant_id": str(env.scope.tenant_id),
        "policy_version": 0,
        "cutoff_at": None,
        "eligible_in_next_batch": 0,
        "more_eligible": False,
    }
    assert env.client.get(PREVIEW + "?tenant_id=x").status_code == 422
    body = {"operation_id": str(uuid4()), "policy_version": 1}
    assert env.client.post(RUNS, headers=headers, json=body).status_code == 409
    assert env.client.post(RUNS, json=body).status_code == 403
    assert (
        env.client.post(RUNS, headers=headers, json={**body, "cutoff_at": "x"}).status_code == 422
    )
    assert (
        env.client.patch(
            POLICY, headers=headers, json={"version": 0, "rationale": RATIONALE}
        ).status_code
        == 422
    )

    initial = policy(env, headers, completed_source_days=30)
    assert initial["expired_session_days"] is None
    assert env.client.post(RUNS, headers=headers, json=body).json()["error"]["code"] == (
        "retention_disabled"
    )
    enabled = policy(env, headers, 1, expired_session_days=7)
    assert enabled["completed_source_days"] == 30 and enabled["expired_session_days"] == 7
    assert env.client.post(RUNS, headers=headers, json=body).json()["error"]["code"] == (
        "version_conflict"
    )
    updated = policy(env, headers, 2, completed_source_days=60)
    assert updated["expired_session_days"] == 7
    assert policy(env, headers, 3, expired_session_days=7) == updated
    disabled = policy(env, headers, 3, expired_session_days=None)
    assert disabled["completed_source_days"] == 60 and disabled["expired_session_days"] is None

    for role in ("analyst", "viewer"):
        role_headers = mutation_headers(signin(env, role))
        assert env.client.get(PREVIEW).status_code == 403
        assert env.client.post(RUNS, headers=role_headers, json=body).status_code == 403
        assert env.client.get(f"{RUNS}/{body['operation_id']}").status_code == 403


def test_expiry_boundary_batch_scope_and_audit_are_preserved(auth_env):
    env = auth_env
    with TestClient(env.app) as prior:
        signin(env, "viewer", client=prior)
        token = prior.cookies.get(COOKIE)
        env.clock.now += timedelta(days=2)
        assert (
            prior.get("/api/v1/auth/me", headers={"Cookie": f"{COOKIE}={token}"}).status_code == 401
        )
        with transaction(env.engine) as session:
            historical_session = session.scalar(select(BrowserSession.id))
            historical_audit = session.execute(
                select(AuditEvent.id, AuditEvent.entry_hash).where(
                    AuditEvent.resource_type == "session",
                    AuditEvent.resource_id == historical_session,
                )
            ).one()

        headers = mutation_headers(signin(env))
        policy(env, headers, expired_session_days=1)
        cutoff = env.clock() - timedelta(days=1)
        eligible = add_sessions(env, cutoff - timedelta(minutes=1), count=99)
        boundary = add_sessions(env, cutoff, revoked_at=cutoff)
        protected = (
            add_sessions(env, cutoff + timedelta(microseconds=1))
            | add_sessions(env, cutoff, revoked_at=cutoff + timedelta(microseconds=1))
            | add_sessions(env, env.clock() + timedelta(seconds=1), revoked_at=cutoff)
            | add_sessions(env, cutoff, foreign=True)
        )
        preview = env.client.get(PREVIEW)
        assert preview.headers["cache-control"] == "no-store"
        assert preview.json()["eligible_in_next_batch"] == 100 and preview.json()["more_eligible"]
        assert set(preview.json()) == {
            "tenant_id",
            "policy_version",
            "cutoff_at",
            "eligible_in_next_batch",
            "more_eligible",
        }

        intent = {"operation_id": str(uuid4()), "policy_version": 1}
        run = env.client.post(RUNS, headers=headers, json=intent)
        assert run.status_code == 200, run.text
        receipt = run.json()
        assert receipt["sessions_removed"] == 100
        assert receipt == env.client.get(f"{RUNS}/{intent['operation_id']}").json()
        assert receipt == env.client.post(RUNS, headers=headers, json=intent).json()
        assert env.client.get(PREVIEW).json()["eligible_in_next_batch"] == 1
        with transaction(env.engine) as session:
            remaining = set(session.scalars(select(BrowserSession.id)))
            assert remaining.isdisjoint(eligible | {historical_session})
            assert boundary | protected <= remaining
        assert (
            prior.get("/api/v1/auth/me", headers={"Cookie": f"{COOKIE}={token}"}).status_code == 401
        )
        assert env.client.get("/api/v1/auth/me").status_code == 200

        next_intent = {"operation_id": str(uuid4()), "policy_version": 1}
        assert (
            env.client.post(RUNS, headers=headers, json=next_intent).json()["sessions_removed"] == 1
        )
        assert env.client.get(PREVIEW).json()["eligible_in_next_batch"] == 0
        assert (
            env.client.post(RUNS, headers=headers, json={**intent, "policy_version": 2}).json()[
                "error"
            ]["code"]
            == "operation_conflict"
        )

    with transaction(env.engine) as session:
        assert set(session.scalars(select(BrowserSession.id))).isdisjoint(boundary)
        assert protected <= set(session.scalars(select(BrowserSession.id)))
        assert (
            session.get(AuditEvent, historical_audit.id).entry_hash == historical_audit.entry_hash
        )
        assert verify_chain(session, env.scope).valid
        changes = session.scalars(
            select(AuditEvent).where(AuditEvent.action == "retention.sessions_removed")
        ).all()
        assert len(changes) == 2
        assert {str(row.resource_id) for row in changes} == {
            intent["operation_id"],
            next_intent["operation_id"],
        }

    foreign_headers = mutation_headers(signin(env, "foreign", tenant="lab-b"))
    assert env.client.get(f"{RUNS}/{intent['operation_id']}").status_code == 404
    assert env.client.post(RUNS, headers=foreign_headers, json=intent).status_code == 409
    assert env.client.get(PREVIEW).json()["eligible_in_next_batch"] == 0


def test_concurrent_same_intent_deletes_only_one_batch(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    policy(env, headers, expired_session_days=1)
    add_sessions(env, env.clock() - timedelta(days=2), count=101)
    cookie = env.client.cookies.get(COOKIE)
    intent = {"operation_id": str(uuid4()), "policy_version": 1}

    def request():
        with TestClient(env.app) as client:
            client.cookies.set(COOKIE, cookie)
            return client.post(RUNS, headers=headers, json=intent)

    with ThreadPoolExecutor(max_workers=2) as pool:
        one, two = [future.result() for future in [pool.submit(request), pool.submit(request)]]
    assert one.status_code == two.status_code == 200
    assert one.json() == two.json() and one.json()["sessions_removed"] == 100
    assert env.client.get(PREVIEW).json()["eligible_in_next_batch"] == 1


@pytest.mark.parametrize("failure", ["audit_insert", "commit"])
def test_database_failure_rolls_back_cleanup_receipt_and_audit(auth_env, failure):
    env = auth_env
    headers = mutation_headers(signin(env))
    policy(env, headers, expired_session_days=1)
    eligible = add_sessions(env, env.clock() - timedelta(days=2))
    with env.engine.begin() as connection:
        if failure == "audit_insert":
            connection.execute(
                text(
                    "ALTER TABLE audit_events ADD CONSTRAINT reject_test_cleanup "
                    "CHECK (action <> 'retention.sessions_removed')"
                )
            )
        else:
            connection.execute(text("CREATE TABLE test_cleanup_commit (id uuid PRIMARY KEY)"))
            connection.execute(
                text(
                    "ALTER TABLE session_retention_runs ADD CONSTRAINT reject_test_cleanup "
                    "FOREIGN KEY (id) REFERENCES test_cleanup_commit (id) "
                    "DEFERRABLE INITIALLY DEFERRED"
                )
            )
    intent = {"operation_id": str(uuid4()), "policy_version": 1}
    response = env.client.post(RUNS, headers=headers, json=intent)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "resource_conflict"
    assert env.client.get(f"{RUNS}/{intent['operation_id']}").status_code == 404
    with transaction(env.engine) as session:
        assert eligible <= set(session.scalars(select(BrowserSession.id)))
        assert list(session.scalars(select(SessionRetentionRun.id))) == []
        assert (
            session.scalar(
                select(AuditEvent.id).where(AuditEvent.action == "retention.sessions_removed")
            )
            is None
        )
        assert verify_chain(session, env.scope).valid


def test_prior_upgrade_preserves_existing_policy_and_sessions(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    source_only = policy(env, headers, completed_source_days=30)
    with env.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0022_retention_source_indexes")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        assert connection.scalar(select(RetentionPolicyRevision.expired_session_days)) is None
    assert env.client.get(POLICY).json() == source_only
    assert env.client.get("/api/v1/auth/me").status_code == 200
    policy(env, headers, 1, expired_session_days=1)
    with pytest.raises(RuntimeError, match="Browser session retention history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0022_retention_source_indexes")
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
