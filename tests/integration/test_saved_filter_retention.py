"""Owner authority and recoverable private-filter expiry on PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.retention import recovery
from mediguard_api.saved_filters.models import (
    SavedFilter,
    SavedFilterExpiry,
    SavedFilterRetentionRun,
)
from sqlalchemy import select, text

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_saved_filters import ROOT, insert_filters, payload

pytestmark = pytest.mark.postgres
POLICY = ROOT + "/retention"
PREVIEW = POLICY + "/preview"
RUNS = POLICY + "/runs"
PREVIOUS = "0025_heartbeat_retention"


def save(env, headers, name, resource="alerts"):
    response = env.client.post(ROOT, headers=headers, json=payload(resource, name))
    assert response.status_code == 201
    return response.json()


def set_period(env, headers, version, days):
    return env.client.patch(
        POLICY, headers=headers, json={"version": version, "retention_days": days}
    )


def approve(env, headers, version, operation=None):
    return env.client.post(
        RUNS,
        headers=headers,
        json={"policy_version": version, "operation_id": str(operation or uuid4())},
    )


def test_owner_policy_and_receipt_are_private_even_to_another_admin(auth_env):
    env = auth_env
    assert env.client.get(POLICY).status_code == 401
    headers = mutation_headers(signin(env, "viewer"))
    candidate = save(env, headers, "Personal synthetic view")
    initial = env.client.get(POLICY).json()
    assert initial == {
        "tenant_id": str(env.scope.tenant_id),
        "owner_id": str(env.ids["viewer"]),
        "version": 0,
        "retention_days": None,
        "approved_at": None,
    }
    assert env.client.patch(POLICY, json={"version": 0, "retention_days": 1}).status_code == 403
    for extra in (
        {"owner_id": str(env.ids["admin"])},
        {"tenant_id": str(env.foreign_scope.tenant_id)},
    ):
        assert (
            env.client.patch(
                POLICY, headers=headers, json={"version": 0, "retention_days": 1, **extra}
            ).status_code
            == 422
        )
    assert set_period(env, headers, 0, None).json() == initial
    assert set_period(env, headers, 0, 1).status_code == 200
    assert set_period(env, headers, 0, 2).status_code == 409

    owner = mutation_headers(signin(env, "admin"))
    local = save(env, owner, "Another owner's view")
    foreign = mutation_headers(signin(env, "foreign", tenant="lab-b"))
    remote = save(env, foreign, "Separate tenant view")
    env.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(env, "viewer"))
    assert env.client.get(PREVIEW).json()["eligible_in_next_batch"] == 1
    applied = approve(env, headers, 1)
    assert applied.status_code == 200
    receipt = applied.json()
    assert receipt["filters_removed"] == 1 and receipt["includes_events"] is False
    assert env.client.get(f"{ROOT}/{candidate['id']}").status_code == 404
    path = f"{RUNS}/{receipt['id']}"
    assert env.client.get(path).json() == receipt
    for role, record, tenant in (("admin", local, "lab-a"), ("foreign", remote, "lab-b")):
        signin(env, role, tenant=tenant)
        assert env.client.get(POLICY).json()["retention_days"] is None
        assert env.client.get(PREVIEW).json()["eligible_in_next_batch"] == 0
        assert env.client.get(path).status_code == 404
        assert env.client.get(f"{ROOT}/{record['id']}").json() == record
    with transaction(env.engine) as session:
        marker = session.scalar(select(SavedFilterExpiry))
        assert marker is not None
        assert marker.filter_id == UUID(candidate["id"]) and marker.owner_id == env.ids["viewer"]
        assert marker.resource == "alerts" and marker.deleted_version == 1
        assert not {"name", "filters"} & set(SavedFilterExpiry.__table__.columns.keys())
        audit = session.scalar(
            select(AuditEvent).where(AuditEvent.action == "saved_filter.retention_applied")
        )
        assert audit is not None and audit.user_actor_id == env.ids["viewer"]
        assert verify_chain(session, env.scope).valid
    with recovery.snapshot(env.engine) as snapshot:
        record = recovery.capture_record(snapshot)
        assert recovery.check_record(record, snapshot).saved_filter_receipt_count == 1


def test_cutoff_uses_last_saved_change_and_preserves_noop_time(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    old = save(env, headers, "Unchanged filter")
    fresh = save(env, headers, "Recently saved filter")
    assert set_period(env, headers, 0, 1).status_code == 200
    start = env.clock.now
    env.clock.now += timedelta(minutes=10)
    unchanged = env.client.patch(
        f"{ROOT}/{old['id']}",
        headers=headers,
        json={"version": 1, **payload("alerts", old["name"])},
    )
    assert unchanged.status_code == 200 and unchanged.json() == old
    changed = env.client.patch(
        f"{ROOT}/{fresh['id']}",
        headers=headers,
        json={"version": 1, **payload("alerts", "Updated view")},
    )
    assert changed.status_code == 200 and changed.json()["version"] == 2
    env.clock.now -= timedelta(minutes=1)
    rejected = env.client.patch(
        f"{ROOT}/{fresh['id']}",
        headers=headers,
        json={"version": 2, **payload("alerts", "Fictional older-clock change")},
    )
    assert rejected.status_code == 503 and rejected.json()["error"]["code"] == "clock_not_ready"
    env.clock.now = start + timedelta(days=1, microseconds=-1)
    headers = mutation_headers(signin(env, "analyst"))
    assert env.client.get(f"{ROOT}/{old['id']}").status_code == 200
    assert env.client.get(PREVIEW).json()["eligible_in_next_batch"] == 0
    env.clock.now += timedelta(microseconds=1)
    assert env.client.get(PREVIEW).json()["eligible_in_next_batch"] == 1
    applied = approve(env, headers, 1)
    assert applied.status_code == 200 and applied.json()["filters_removed"] == 1
    assert env.client.get(f"{ROOT}/{old['id']}").status_code == 404
    assert env.client.get(f"{ROOT}/{fresh['id']}").json() == changed.json()


def test_demoted_owner_retention_does_not_count_or_delete_event_filters(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env, "analyst"))
    event = save(env, headers, "Private event view", "events")
    alert = save(env, headers, "Private alert view")
    assert set_period(env, headers, 0, 1).status_code == 200
    admin = mutation_headers(signin(env))
    assert (
        env.client.patch(
            f"/api/v1/users/{env.ids['analyst']}",
            headers=admin,
            json={"version": 1, "role": "viewer"},
        ).status_code
        == 200
    )
    env.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(env, "analyst"))
    assert env.client.get(PREVIEW).json()["eligible_in_next_batch"] == 1
    result = approve(env, headers, 1)
    assert result.status_code == 200 and result.json()["filters_removed"] == 1
    assert result.json()["includes_events"] is False
    assert env.client.get(f"{ROOT}/{alert['id']}").status_code == 404
    assert env.client.get(f"{ROOT}/{event['id']}").status_code == 403
    with transaction(env.engine) as session:
        assert session.get(SavedFilter, UUID(event["id"])) is not None


def test_bounded_concurrent_batch_and_replay_after_disabling_policy(auth_env):
    env = auth_env
    for kind in ("events", "alerts", "incidents"):
        insert_filters(env, 50, resource=kind)
    env.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(env, "analyst"))
    assert set_period(env, headers, 0, 1).status_code == 200
    preview = env.client.get(PREVIEW).json()
    assert preview["eligible_in_next_batch"] == 100 and preview["more_eligible"]
    identifier = uuid4()
    ready = Barrier(2)

    def apply():
        ready.wait(timeout=5)
        return approve(env, headers, 1, identifier)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(apply) for _ in range(2)]
        first, retry = (item.result(timeout=10) for item in futures)
    assert first.status_code == retry.status_code == 200
    assert first.json() == retry.json() and first.json()["filters_removed"] == 100
    assert first.json()["includes_events"] is True
    assert env.client.get(PREVIEW).json()["eligible_in_next_batch"] == 50
    assert set_period(env, headers, 1, None).status_code == 200
    assert approve(env, headers, 1, identifier).json() == first.json()
    assert approve(env, headers, 2, identifier).json()["error"]["code"] == "operation_conflict"
    assert approve(env, headers, 1).json()["error"]["code"] == "version_conflict"
    assert approve(env, headers, 2).json()["error"]["code"] == "retention_disabled"
    with transaction(env.engine) as session:
        marked = session.scalars(select(SavedFilterExpiry)).all()
        assert len(marked) == 100 and {marker.run_id for marker in marked} == {identifier}
        approvals = session.scalars(
            select(AuditEvent).where(AuditEvent.action == "saved_filter.retention_applied")
        ).all()
        assert len(approvals) == 1 and verify_chain(session, env.scope).valid


@pytest.mark.parametrize("fault", ["audit", "deferred_commit"])
def test_failed_approval_rolls_back_deleted_filter_and_metadata(auth_env, fault):
    env = auth_env
    headers = mutation_headers(signin(env, "viewer"))
    saved = save(env, headers, "Fictional retained on failure")
    env.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(env, "viewer"))
    assert set_period(env, headers, 0, 1).status_code == 200
    with env.engine.begin() as connection:
        if fault == "audit":
            connection.exec_driver_sql(
                "ALTER TABLE audit_events ADD CONSTRAINT reject_saved_filter_retention "
                "CHECK (action <> 'saved_filter.retention_applied')"
            )
        else:
            connection.exec_driver_sql(
                "CREATE TABLE test_saved_filter_commit (id uuid PRIMARY KEY)"
            )
            connection.exec_driver_sql(
                "ALTER TABLE saved_filter_expiries ADD CONSTRAINT reject_saved_filter_commit "
                "FOREIGN KEY (filter_id) REFERENCES test_saved_filter_commit (id) "
                "DEFERRABLE INITIALLY DEFERRED"
            )
    identifier = uuid4()
    assert approve(env, headers, 1, identifier).status_code == 409
    assert env.client.get(f"{RUNS}/{identifier}").status_code == 404
    assert env.client.get(f"{ROOT}/{saved['id']}").json() == saved
    with transaction(env.engine) as session:
        assert session.scalar(select(SavedFilterRetentionRun.id)) is None
        assert session.scalar(select(SavedFilterExpiry.filter_id)) is None
        assert verify_chain(session, env.scope).valid


def test_upgrade_preserves_previous_filters_and_refuses_to_discard_policy_history(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env, "viewer"))
    saved = save(env, headers, "Existing fictional filter")
    with env.engine.begin() as connection:
        sample = text("SELECT to_jsonb(t)::text FROM saved_filters t")
        before = connection.scalar(sample)
        command.downgrade(migration_config(connection), PREVIOUS)
        assert connection.scalar(sample) == before
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        assert connection.scalar(sample) == before
    assert env.client.get(f"{ROOT}/{saved['id']}").json() == saved
    assert env.client.get(POLICY).json()["version"] == 0
    assert set_period(env, headers, 0, 2).status_code == 200
    with pytest.raises(RuntimeError, match="Saved-filter retention history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)
