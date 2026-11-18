"""Test visibility while fenced metadata still exists in PostgreSQL."""

from uuid import uuid4

import pytest
from mediguard_api.db import transaction
from mediguard_api.detection import worker
from mediguard_api.detection.models import NetworkAlert, NetworkIncident
from mediguard_api.retention.models import RetentionPolicyRevision
from sqlalchemy import select

from tests.integration.auth_support import signin
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_exports import exports, selection
from tests.integration.test_exports import send as export
from tests.integration.test_retention_eligibility import completed_reviewed_source
from tests.integration.test_retention_source_guards import domain_snapshot, mark_expired
from tests.integration.test_retention_storage import policy_values
from tests.integration.test_retention_storage import source_storage as source_storage
from tests.integration.test_source_completion import complete, ready
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres


@pytest.fixture
def two_completed_sources(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    devices, _ = configuration(env, source, baseline="missing")
    old = ready(env)
    current = ready(env, simulation_run_id=str(uuid4()))
    old_done = complete(env, old)
    assert old_done.status_code == complete(env, current).status_code == 200
    with transaction(env.auth.engine) as session:
        session.add(RetentionPolicyRevision(**policy_values(env.auth)))
    items = env.auth.client.get("/api/v1/events").json()["items"]
    ids = {item["source_session_id"]: item["id"] for item in items}
    assert len(ids) == 2
    return (env, old, old_done.json()), current, ids, devices[0]


@pytest.mark.parametrize("state", ["pending", "failed", "done"])
def test_persisted_fence_hides_event_pages_detail_counts_and_groups(two_completed_sources, state):
    fixture, active, ids, device = two_completed_sources
    env, source, _ = fixture
    client = env.auth.client
    doomed = ids[source["id"]]
    remaining = ids[active["id"]]
    peer_path = f"/api/v1/devices/{device}/peers"
    assert client.get(peer_path).json()["items"][0]["event_count"] == "2"
    mark_expired(fixture, state)
    before = domain_snapshot(env)
    page = client.get("/api/v1/events", params={"limit": 1}).json()
    assert [item["id"] for item in page["items"]] == [remaining]
    assert page["next_cursor"] is None
    filtered = client.get("/api/v1/events", params={"source_session_id": source["id"]})
    assert filtered.status_code == 200
    assert filtered.json() == {"items": [], "next_cursor": None}
    detail = client.get(f"/api/v1/events/{doomed}")
    absent = client.get(f"/api/v1/events/{uuid4()}")
    assert detail.status_code == absent.status_code == 404
    assert detail.json()["error"] == absent.json()["error"]
    assert client.get(f"/api/v1/events/{remaining}").status_code == 200
    assert domain_snapshot(env) == before
    signin(env.auth, "viewer")
    summary = client.get("/api/v1/dashboard/summary").json()["events"]
    assert summary["retained"] == summary["resolved_identity"] == "1"
    groups = client.get(peer_path).json()["items"]
    assert len(groups) == 1 and groups[0]["event_count"] == "1"
    assert client.get("/api/v1/events").status_code == 403


def test_mixed_expired_event_export_fails_without_receipt_or_audit(two_completed_sources):
    fixture, active, ids, _ = two_completed_sources
    env, source, _ = fixture
    mark_expired(fixture)
    before = exports(env)
    active_item = {"kind": "event", "id": ids[active["id"]]}
    expired_item = {"kind": "event", "id": ids[source["id"]]}
    refused = export(env, env.info, selection("events", [active_item, expired_item]))
    assert refused.status_code == 404
    assert refused.json()["error"]["code"] == "export_selection_unavailable"
    assert "csv_content" not in refused.json() and expired_item["id"] not in refused.text
    assert exports(env) == before
    accepted = export(env, env.info, selection("events", [active_item]))
    assert accepted.status_code == 200 and accepted.json()["row_count"] == 1
    assert len(exports(env)) == len(before) + 1


@pytest.mark.parametrize("surface", ["evidence", "failure-snapshots", "bundle"])
def test_fence_conflicting_with_positive_evidence_entirely_fails_closed(sensor_env, surface):
    env = sensor_env
    fixture = completed_reviewed_source(env, "failures")
    with transaction(env.auth.engine) as session:
        session.add(RetentionPolicyRevision(**policy_values(env.auth)))
        alert = session.scalar(
            select(NetworkAlert.id).where(
                NetworkAlert.tenant_id == env.auth.scope.tenant_id,
                NetworkAlert.rule_id == "NET-003",
            )
        )
        incident = session.scalar(
            select(NetworkIncident.id).where(NetworkIncident.tenant_id == env.auth.scope.tenant_id)
        )
    assert alert is not None and incident is not None
    path = (
        f"/api/v1/incidents/{incident}/evidence-bundle"
        if surface == "bundle"
        else f"/api/v1/alerts/{alert}/{surface}"
    )
    query = {"kind": "network"} if surface == "bundle" else {"kind": "network", "limit": 1}
    client = env.auth.client
    assert client.get(path, params=query).status_code == 200
    mark_expired(fixture, "failed")
    before = domain_snapshot(env)
    response = client.get(path, params=query)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "evidence_unavailable"
    assert "items" not in response.json() and fixture[1]["id"] not in response.text
    assert domain_snapshot(env) == before


@pytest.mark.parametrize("queue", ["dispatch", "rule"])
@pytest.mark.parametrize("already_leased", [False, True])
def test_fence_stops_durable_worker_claim_completion_and_retry(
    source_storage, queue, already_leased
):
    env, _, _ = source_storage
    engine, scope, clock = env.auth.engine, env.auth.scope, env.auth.clock
    if queue == "rule":
        for _ in range(2):
            job = worker.claim(engine, scope, "dispatch", clock())
            assert isinstance(job, worker.Lease)
            assert worker.complete(engine, job, clock)
    lease = worker.claim(engine, scope, queue, clock()) if already_leased else None
    mark_expired(source_storage, "failed")
    before = domain_snapshot(env)
    if already_leased:
        assert isinstance(lease, worker.Lease)
        with pytest.raises(worker.LeaseLost):
            worker.complete(engine, lease, clock)
        assert worker.fail(engine, lease, clock()) == "lease_lost"
    assert worker.claim(engine, scope, queue, clock()) is None
    assert domain_snapshot(env) == before
