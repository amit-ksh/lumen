"""Exercise closed-case retention review through the typed administrator API."""

from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.db import transaction
from mediguard_api.detection.models import NetworkIncident
from mediguard_api.investigations.models import InvestigationHandle, InvestigationReceipt
from mediguard_api.investigations.registry import state
from mediguard_api.retention.models import RetentionPolicyRevision
from sqlalchemy import select, text, update

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_investigation_holds import change, create, intent, workflow
from tests.integration.test_investigation_reads import INCIDENTS, prepare

pytestmark = pytest.mark.postgres
POLICY = "/api/v1/retention-policy"
PREVIOUS = "0027_investigation_holds"
FIELD = "closed_investigation_days"
RESOLVE = {"status": "resolved", "rationale": "Reviewed fictional investigation evidence"}


def set_days(env, headers, version, days, **durations):
    return env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": version,
            FIELD: days,
            "rationale": "Reviewed fictional closed case retention period",
            **durations,
        },
    )


def review(env, path, kind="manual"):
    return env.client.get(path + "/retention-expiry", params={"kind": kind})


def test_expiry_review_exactly_uses_latest_human_update_or_hold_release(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    path = create(env, headers)
    assert review(env, path).json()["timing"] == "not_resolved"
    env.clock.now += timedelta(seconds=1)
    closure = workflow(env, headers, path, "status", "PATCH", 1, RESOLVE)
    disabled = review(env, path).json()
    assert disabled["timing"] == "policy_disabled" and disabled["cutoff_at"] is None
    assert disabled["retention_age_basis_at"] == disabled["closed_at"]
    assert set_days(env, headers, 0, 1).status_code == 200
    assert change(env, headers, path, intent(case_version=2)).status_code == 200
    held = review(env, path).json()
    assert held["timing"] == "held" and held["retention_age_basis_at"] is None

    env.clock.now += timedelta(seconds=1)
    assert change(env, headers, path, intent(False, 1, 2)).status_code == 200
    released = review(env, path).json()
    assert released["timing"] == "age_not_reached"
    assert released["hold_version"] == 2
    assert datetime.fromisoformat(released["retention_age_basis_at"]) == env.clock.now

    env.clock.now += timedelta(seconds=1)
    workflow(env, headers, path, "notes", "POST", 2, {"body": "Later fictional human review"})
    basis = env.clock.now
    env.clock.now = basis - timedelta(microseconds=1)
    future = review(env, path)
    assert future.status_code == 503 and future.json()["error"]["code"] == "clock_not_ready"
    env.clock.now = basis + timedelta(days=1, microseconds=-1)
    headers = mutation_headers(signin(env))
    earlier = review(env, path).json()
    assert earlier["timing"] == "age_not_reached" and earlier["investigation_version"] == 3
    assert datetime.fromisoformat(earlier["retention_age_basis_at"]) == basis
    env.clock.now += timedelta(microseconds=1)
    exact = review(env, path).json()
    assert exact["timing"] == "age_reached" and exact["policy_version"] == 1
    assert exact["retention_age_basis_at"] == exact["cutoff_at"]
    assert env.client.get(path, params={"kind": "manual"}).status_code == 200

    with transaction(env.engine) as session:
        receipt = session.get(
            InvestigationReceipt,
            (env.scope.tenant_id, env.ids["admin"], UUID(closure["operation_id"])),
        )
        assert receipt is not None
        receipt.recorded_at += timedelta(microseconds=1)
    unverified = review(env, path).json()
    assert unverified["timing"] == "closure_unverified"
    assert unverified["retention_age_basis_at"] is None

    workflow(env, headers, path, "reopen", "POST", 3, {"rationale": "Fictional review reopened"})
    reopened = review(env, path).json()
    assert reopened["timing"] == "not_resolved" and reopened["retention_age_basis_at"] is None


def test_policy_is_explicit_scoped_and_downgrade_preserves_approval(auth_env):
    env = auth_env
    assert env.client.get(POLICY).status_code == 401
    headers = mutation_headers(signin(env))
    assert env.client.get(POLICY).json()[FIELD] is None
    path = create(env, headers)
    existing = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 0,
            "completed_source_days": 90,
            "rationale": "Reviewed earlier synthetic source policy",
        },
    )
    assert existing.status_code == 200
    held = change(env, headers, path, intent())
    assert held.status_code == 200
    with env.engine.begin() as connection:
        command.downgrade(migration_config(connection), PREVIOUS)
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    assert env.client.get(POLICY).json() == existing.json()
    surviving_hold = env.client.get(path + "/retention-hold", params={"kind": "manual"})
    assert surviving_hold.status_code == 200
    assert surviving_hold.json()["latest_change"] == held.json()
    for value in (0, 3651, "1", True):
        assert set_days(env, headers, 1, value).status_code == 422
    assert set_days(env, {}, 1, 5).status_code == 403
    approved = set_days(env, headers, 1, 30)
    assert approved.status_code == 200 and approved.json()[FIELD] == 30
    assert set_days(env, headers, 1, None).status_code == 409
    assert set_days(env, headers, 2, 30).json()["version"] == 2
    changed = env.client.patch(
        POLICY,
        headers=headers,
        json={"version": 2, "expired_session_days": 3, "rationale": "Reviewed session policy"},
    ).json()
    assert (changed[FIELD], changed["completed_source_days"], changed["expired_session_days"]) == (
        30,
        90,
        3,
    )
    disabled = set_days(env, headers, 3, None)
    assert disabled.status_code == 200 and disabled.json()[FIELD] is None
    with transaction(env.engine) as session:
        audited = session.scalars(
            select(AuditEvent.details)
            .where(
                AuditEvent.tenant_id == env.scope.tenant_id,
                AuditEvent.action == "retention.policy_updated",
            )
            .order_by(AuditEvent.sequence)
        ).all()
        assert len(audited) == 4
        assert audited[0]["fields_changed"] == ["version", "completed_source_days"]
        assert audited[1]["fields_changed"] == ["version", FIELD]
        assert audited[-1]["fields_changed"] == ["version", FIELD]
    for role in ("viewer", "analyst"):
        role_headers = mutation_headers(signin(env, role))
        assert review(env, path).status_code == 403
        assert set_days(env, role_headers, 4, 15).status_code == 403
    signin(env, "foreign", tenant="lab-b")
    assert review(env, path).status_code == 404
    assert env.client.get(POLICY).json()[FIELD] is None

    with pytest.raises(RuntimeError, match="Closed investigation retention history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)
    with env.engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == (
            "0028_investigation_expiry_policy"
        )

    with transaction(env.engine) as session:
        session.execute(
            update(RetentionPolicyRevision)
            .where(RetentionPolicyRevision.tenant_id == env.scope.tenant_id)
            .values(closed_investigation_days=None)
        )
    with pytest.raises(RuntimeError, match="Closed investigation retention history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), PREVIOUS)


def test_registered_legacy_resolution_needs_a_matching_human_decision(sensor_env):
    prepare(sensor_env)
    env = sensor_env.auth
    headers = mutation_headers(signin(env))
    item = env.client.get(INCIDENTS, params={"kind": "network"}).json()["items"][0]
    path = INCIDENTS + "/" + item["id"]
    key = UUID(item["id"])
    with transaction(env.engine) as session:
        case = session.get(NetworkIncident, key)
        handle = session.get(InvestigationHandle, (env.scope.tenant_id, "network", key))
        assert case is not None and handle is not None
        case.status = "resolved"
        case.resolved_at = env.clock.now
        case.resolution_reason = "Fictional legacy disposition"
        handle.initial_state = state(case)
    assert set_days(env, headers, 0, 1).status_code == 200
    env.clock.now += timedelta(days=2)
    signin(env)
    assessed = review(env, path, "network").json()
    assert assessed["timing"] == "closure_unverified"
    assert assessed["closed_at"] is not None and assessed["retention_age_basis_at"] is None
    assert review(env, path, "sensor").status_code == 404
    suffix = "/retention-expiry?kind=network"
    for query in ("&kind=network", "&tenant_id=other", "&days=42"):
        assert env.client.get(path + suffix + query).status_code == 422


@pytest.mark.parametrize("kind", ["network", "sensor"])
def test_automatic_case_review_requires_human_resolution_and_keeps_evidence(sensor_env, kind):
    prepare(sensor_env)
    env = sensor_env.auth
    headers = mutation_headers(signin(env))
    item = env.client.get(INCIDENTS, params={"kind": kind}).json()["items"][0]
    path = INCIDENTS + "/" + item["id"]
    assert set_days(env, headers, 0, 1).status_code == 200
    assert review(env, path, kind).json()["timing"] == "not_resolved"
    original = env.client.get(path + "/alerts", params={"kind": kind}).json()["items"]
    assert original

    def advancing_clock():
        env.clock.now += timedelta(microseconds=1)
        return env.clock.now

    env.app.state.auth.clock = advancing_clock
    try:
        closed = env.client.patch(
            path + "/status",
            params={"kind": kind},
            headers=headers,
            json={"operation_id": str(uuid4()), "expected_version": item["version"], **RESOLVE},
        )
    finally:
        env.app.state.auth.clock = env.clock
    assert closed.status_code == 200
    env.clock.now += timedelta(days=2)
    signin(env)
    assessment = review(env, path, kind).json()
    assert assessment["timing"] == "age_reached"
    assert datetime.fromisoformat(assessment["closed_at"]) < datetime.fromisoformat(
        assessment["retention_age_basis_at"]
    )
    assert env.client.get(path + "/alerts", params={"kind": kind}).json()["items"] == original
