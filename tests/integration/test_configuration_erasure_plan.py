"""Exercise the bounded configuration erasure preview through the administrator API."""

from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.baselines.models import BaselineRevision
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import effective_baseline, publish_baseline
from mediguard_api.db import transaction
from mediguard_api.inventory.models import MappingRevision
from mediguard_api.retention.recovery import capture_record, snapshot
from mediguard_contracts.fixture_catalog import approved_fixtures
from sqlalchemy import delete, update

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_configuration_retention_approval import (
    RECEIPTS,
    create_shadowed_revision,
    intent,
)
from tests.integration.test_configuration_retention_review import PATH
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_retention_api import POLICY

pytestmark = pytest.mark.postgres


def approved_revision(sensor_env, kind, *, with_services=False):
    env, path, revision, timing, _ = create_shadowed_revision(
        sensor_env, kind, with_services=with_services
    )
    env.clock.now = datetime.fromisoformat(timing["review_after"])
    headers = mutation_headers(signin(env))
    approved = env.client.post(path + "/approval", headers=headers, json=intent(timing))
    assert approved.status_code == 200, approved.text
    receipt = approved.json()
    return env, path, revision, headers, receipt, f"{RECEIPTS}/{receipt['id']}/erasure"


@pytest.mark.parametrize(("kind", "peers"), [("baseline", 1), ("mapping", 0)])
def test_erasure_plan_is_exact_bounded_read_only_and_tenant_owned(sensor_env, kind, peers):
    env, path, revision, headers, receipt, target = approved_revision(sensor_env, kind)
    with snapshot(env.engine) as before:
        trusted = capture_record(before)

    preview = fetch(env.client, target)
    assert preview == {
        "approval_id": receipt["id"],
        "tenant_id": str(env.scope.tenant_id),
        "kind": kind,
        "revision_id": str(revision),
        "parent_id": receipt["parent_id"],
        "revision_version": 1,
        "policy_version": receipt["policy_version"],
        "selection_window": None,
        "peer_rows": peers,
        "service_rows": 0,
        "plan_sha256": preview["plan_sha256"],
        "execution_available": True,
    }
    assert len(preview["plan_sha256"]) == 64
    env.clock.now += timedelta(seconds=3)
    assert fetch(env.client, target) == preview
    assert env.client.get(target, params={"tenant_id": str(env.scope.tenant_id)}).status_code == 422
    assert env.client.post(target, headers=headers, json={}).status_code == 422
    with snapshot(env.engine) as after:
        assert capture_record(after) == trusted

    signin(env, "foreign", tenant="lab-b")
    assert env.client.get(target).status_code == 404
    signin(env, "viewer")
    assert env.client.get(target).status_code == 403
    signin(env, "analyst")
    assert env.client.get(target).status_code == 403

    headers = mutation_headers(signin(env))
    changed = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 1,
            "expired_session_days": 4,
            "rationale": "Re-evaluate plans after an independent policy revision",
        },
    )
    assert changed.status_code == 200
    stale = env.client.get(target)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "configuration_erasure_review_changed"
    assert fetch(env.client, target.removesuffix("/erasure")) == receipt
    fresh = env.client.post(
        path + "/approval", headers=headers, json=intent(fetch(env.client, path)["timing"])
    )
    assert fresh.status_code == 200
    new_plan = fetch(env.client, f"{RECEIPTS}/{fresh.json()['id']}/erasure")
    assert new_plan["plan_sha256"] != preview["plan_sha256"]


def test_erasure_plan_refuses_a_same_row_content_change(sensor_env):
    env, _, revision, _, _, target = approved_revision(sensor_env, "mapping")
    assert fetch(env.client, target)["kind"] == "mapping"
    with transaction(env.engine) as session:
        session.execute(
            update(MappingRevision)
            .where(MappingRevision.tenant_id == env.scope.tenant_id, MappingRevision.id == revision)
            .values(rationale="Different synthetic rationale with unchanged publication count")
        )
    stale = env.client.get(target)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "configuration_erasure_review_changed"


def test_retired_baseline_plan_retains_its_selector_interval(sensor_env, monkeypatch):
    env = sensor_env.auth
    earliest = min(fixture.synthetic_start_at for fixture in approved_fixtures())
    start = earliest - timedelta(days=7)
    end = start + timedelta(days=1)
    devices, _ = configuration(sensor_env, {"synthetic_start_at": start.isoformat()})
    device, segment = devices[0], UUID(sensor_env.segment["id"])

    with transaction(env.engine) as session:
        retired = publish_baseline(
            session,
            env.scope,
            env.ids["admin"],
            device,
            segment,
            BaselinePublish(
                expected_version=1,
                state="retired",
                peers=[],
                services=[],
                rationale="Retire the synthetic baseline in its historical interval",
            ),
            start,
            uuid4(),
        ).id
        publish_baseline(
            session,
            env.scope,
            env.ids["admin"],
            device,
            segment,
            BaselinePublish(
                expected_version=2,
                peers=[],
                services=[],
                rationale="Supersede the historical retired synthetic revision",
            ),
            end,
            uuid4(),
        )
        at = start + timedelta(microseconds=1)
        assert effective_baseline(session, env.scope, device, segment, at).reason == "retired"
        with session.begin_nested() as trial:
            session.execute(
                delete(BaselineRevision).where(
                    BaselineRevision.tenant_id == env.scope.tenant_id,
                    BaselineRevision.id == retired,
                )
            )
            assert effective_baseline(session, env.scope, device, segment, at).reason == "active"
            trial.rollback()
        assert effective_baseline(session, env.scope, device, segment, at).reason == "retired"

    headers = mutation_headers(signin(env))
    policy = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 0,
            "configuration_revision_days": 1,
            "rationale": "Review a completed synthetic configuration interval",
        },
    )
    assert policy.status_code == 200, policy.text
    revision = f"{PATH}/baseline/{retired}"
    timing = fetch(env.client, revision)["timing"]
    approved = env.client.post(revision + "/approval", headers=headers, json=intent(timing))
    assert approved.status_code == 200, approved.text
    target = f"{RECEIPTS}/{approved.json()['id']}/erasure"
    window = fetch(env.client, target)["selection_window"]
    assert datetime.fromisoformat(window["start"]) == start
    assert datetime.fromisoformat(window["until"]) == end

    later_catalogue = approved_fixtures()
    new_window = later_catalogue[0].model_copy(
        update={"synthetic_start_at": start, "synthetic_end_at": start + timedelta(seconds=1)}
    )
    monkeypatch.setattr(
        "mediguard_api.retention.configuration.approved_fixtures",
        lambda: (new_window, *later_catalogue[1:]),
    )
    assert fetch(env.client, revision)["overlapping_reviewed_fixtures"] == 1
    refused = env.client.get(target)
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "configuration_erasure_review_changed"


def test_erasure_plan_refuses_to_predate_approval(sensor_env):
    env, path, _, headers, _, _ = approved_revision(sensor_env, "mapping")
    env.clock.now += timedelta(seconds=1)
    first = fetch(env.client, path)
    assert first["matching_approval_id"]
    # A new policy fingerprint can be approved later than its already elapsed deadline.
    policy = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 1,
            "expired_session_days": 3,
            "rationale": "Shift the approved fingerprint without changing the deadline",
        },
    )
    assert policy.status_code == 200, policy.text
    timing = fetch(env.client, path)["timing"]
    env.clock.now += timedelta(seconds=1)
    approved = env.client.post(path + "/approval", headers=headers, json=intent(timing))
    assert approved.status_code == 200, approved.text
    target = f"{RECEIPTS}/{approved.json()['id']}/erasure"
    assert env.client.get(target).status_code == 200
    env.clock.now -= timedelta(microseconds=1)
    refused = env.client.get(target)
    assert refused.status_code == 503
    assert refused.json()["error"]["code"] == "clock_not_ready"
