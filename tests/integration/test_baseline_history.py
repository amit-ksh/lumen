from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.baselines.models import BaselinePeer, BaselineRevision
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline, snapshot_view
from mediguard_api.db import transaction
from mediguard_api.errors import ApiError
from sqlalchemy import delete, select

from tests.integration.auth_support import mutation_headers
from tests.integration.baseline_support import body, path, publish, resolve

pytestmark = pytest.mark.postgres


def test_exact_effective_edges_and_expiry_never_resurrect_previous_policy(inventory_env):
    env = inventory_env
    origin = env.auth.clock()
    first = publish(env)
    env.auth.clock.now += timedelta(seconds=1)
    start, end = origin + timedelta(seconds=10), origin + timedelta(seconds=20)
    second = publish(
        env,
        expected_version=1,
        effective_from=start.isoformat(),
        effective_until=end.isoformat(),
        peers=[],
        services=[],
    )
    assert resolve(env, origin - timedelta(microseconds=1)).reason == "not_yet_effective"
    assert resolve(env, start - timedelta(microseconds=1)).selected.id == UUID(first["id"])
    assert resolve(env, start).selected.id == UUID(second["id"])
    assert resolve(env, end - timedelta(microseconds=1)).status == "active"
    expired = resolve(env, end)
    assert expired.reason == "expired" and expired.selected.id == UUID(second["id"])
    assert resolve(env, end + timedelta(days=1)).reason == "expired"


def test_later_publication_cancels_future_schedule_even_with_same_start(inventory_env):
    env = inventory_env
    origin = env.auth.clock()
    publish(env)
    env.auth.clock.now += timedelta(seconds=1)
    future = origin + timedelta(seconds=30)
    publish(env, expected_version=1, effective_from=future.isoformat())
    env.auth.clock.now += timedelta(seconds=1)
    cancellation = publish(env, expected_version=2, state="retired", peers=[], services=[])
    assert resolve(env, env.auth.clock()).reason == "retired"
    assert resolve(env, future).selected.id == UUID(cancellation["id"])
    env.auth.clock.now += timedelta(seconds=1)
    final = publish(
        env, expected_version=3, effective_from=future.isoformat(), peers=[], services=[]
    )
    at = resolve(env, future)
    assert at.status == "active" and at.selected.id == UUID(final["id"])
    assert at.selected.peers == []


def test_initial_future_missing_and_empty_active_configuration_are_distinct(inventory_env):
    env = inventory_env
    origin = env.auth.clock()
    assert resolve(env, origin).reason == "missing"
    start = origin + timedelta(seconds=10)
    publish(env, effective_from=start.isoformat(), peers=[], services=[])
    before = resolve(env, origin)
    assert before.reason == "not_yet_effective" and before.selected is None
    active = resolve(env, start)
    assert active.status == "active" and active.selected.peer_count == 0
    assert resolve(env, start, segment=str(uuid4())).reason == "missing"
    foreign = resolve(env, start, scope=env.auth.foreign_scope)
    assert foreign.reason == "missing" and foreign.baseline_id is None


def test_device_archive_preserves_prearchive_policy_and_blocks_new_publication(inventory_env):
    env = inventory_env
    origin = env.auth.clock()
    publish(env)
    env.auth.clock.now += timedelta(seconds=1)
    archived = env.auth.client.post(
        f"/api/v1/devices/{env.device['id']}/archive",
        headers=mutation_headers(env.info),
        json={"version": 1, "rationale": "Fictional inventory retired"},
    )
    assert archived.status_code == 200
    assert resolve(env, origin).status == "active"
    assert resolve(env, env.auth.clock()).reason == "inventory_archived"
    assert (
        env.auth.client.post(
            path(env, history=True),
            headers=mutation_headers(env.info),
            json=body(expected_version=1),
        ).status_code
        == 409
    )


def test_owner_deactivation_does_not_rewrite_approved_history(inventory_env):
    env = inventory_env
    first = publish(env, owner_user_id=str(env.auth.ids["analyst"]))
    deactivated = env.auth.client.patch(
        f"/api/v1/users/{env.auth.ids['analyst']}",
        headers=mutation_headers(env.info),
        json={"version": 1, "active": False},
    )
    assert deactivated.status_code == 200
    assert resolve(env, env.auth.clock()).selected.id == UUID(first["id"])
    result = env.auth.client.post(
        path(env, history=True),
        headers=mutation_headers(env.info),
        json=body(expected_version=1, owner_user_id=str(env.auth.ids["analyst"])),
    )
    assert result.status_code == 422


def test_backdated_or_ended_policy_rejected_without_version_increment(inventory_env):
    env = inventory_env
    for changes in [
        {"effective_from": (env.auth.clock() - timedelta(microseconds=1)).isoformat()},
        {"effective_until": env.auth.clock().isoformat()},
    ]:
        result = env.auth.client.post(
            path(env, history=True), headers=mutation_headers(env.info), json=body(**changes)
        )
        assert result.status_code == 422
    assert env.auth.client.get("/api/v1/baselines").json()["items"] == []
    publish(env)
    # Direct domain call isolates clock regression from independent session clock checks.
    with pytest.raises(ApiError) as error, transaction(env.auth.engine) as session:
        publish_baseline(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            UUID(env.device["id"]),
            UUID(env.segment["id"]),
            BaselinePublish.model_validate(body(expected_version=1)),
            env.auth.clock() - timedelta(seconds=1),
            uuid4(),
        )
    assert error.value.status == 503


def test_domain_checks_current_actor_and_snapshot_tenant(inventory_env):
    env = inventory_env
    first = publish(env)
    with pytest.raises(ApiError) as error, transaction(env.auth.engine) as session:
        publish_baseline(
            session,
            env.auth.scope,
            env.auth.ids["viewer"],
            UUID(env.device["id"]),
            UUID(env.segment["id"]),
            BaselinePublish.model_validate(body(expected_version=1)),
            env.auth.clock(),
            uuid4(),
        )
    assert error.value.status == 403
    with transaction(env.auth.engine) as session:
        row = session.scalar(
            select(BaselineRevision).where(
                BaselineRevision.tenant_id == env.auth.scope.tenant_id,
                BaselineRevision.id == UUID(first["id"]),
            )
        )
        with pytest.raises(ApiError) as error:
            snapshot_view(session, env.auth.foreign_scope, row)
        assert error.value.status == 404


def test_missing_snapshot_entries_fail_closed_instead_of_returning_partial_policy(inventory_env):
    env = inventory_env
    first = publish(env)
    # Simulate privileged DB damage; application has no destructive policy endpoint.
    with transaction(env.auth.engine) as session:
        from mediguard_api.baselines.models import BaselineService

        session.execute(
            delete(BaselineService).where(
                BaselineService.tenant_id == env.auth.scope.tenant_id,
                BaselineService.revision_id == UUID(first["id"]),
            )
        )
        session.execute(
            delete(BaselinePeer).where(
                BaselinePeer.tenant_id == env.auth.scope.tenant_id,
                BaselinePeer.revision_id == UUID(first["id"]),
            )
        )
    assert env.auth.client.get(path(env)).status_code == 503


def test_container_pagination_and_segment_filters_remain_bounded(inventory_env):
    env = inventory_env
    publish(env)
    segment = env.auth.client.post(
        "/api/v1/capture-segments",
        headers=mutation_headers(env.info),
        json={"slug": "second-lab", "name": "Fictional second", "capture_scope": "Synthetic only"},
    ).json()
    second = env.auth.client.post(
        f"/api/v1/devices/{env.device['id']}/baseline/revisions?capture_segment_id={segment['id']}",
        headers=mutation_headers(env.info),
        json=body(peers=[], services=[]),
    )
    assert second.status_code == 201
    first = env.auth.client.get("/api/v1/baselines", params={"limit": 1}).json()
    last = env.auth.client.get(
        "/api/v1/baselines", params={"limit": 1, "after": first["next_cursor"]}
    ).json()
    assert len(first["items"]) == len(last["items"]) == 1 and last["next_cursor"] is None
    assert first["items"][0]["id"] != last["items"][0]["id"]
    scoped = env.auth.client.get(
        "/api/v1/baselines", params={"capture_segment_id": segment["id"]}
    ).json()
    assert [item["id"] for item in scoped["items"]] == [second.json()["baseline_id"]]
    assert resolve(env, env.auth.clock()).selected.peer_count == 1
