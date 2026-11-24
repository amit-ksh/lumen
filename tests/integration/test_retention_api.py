"""Exercise retention through the administrator API and installed worker entry point."""

from uuid import UUID, uuid4

import pytest
from mediguard_api.db import transaction
from mediguard_api.detection.__main__ import run_batch
from mediguard_api.retention.models import RetentionRun

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.sensor_support import bearer
from tests.integration.test_retention_eligibility import mature_source as mature_source
from tests.integration.test_retention_storage import source_storage as source_storage
from tests.integration.test_source_completion import ready

pytestmark = pytest.mark.postgres

POLICY = "/api/v1/retention-policy"
CANDIDATES = "/api/v1/retention-candidates"
RUNS = "/api/v1/retention-runs"


def test_policy_uses_current_browser_authority_and_updates_workspace_fact(auth_env):
    env = auth_env
    client = env.client
    assert client.get(POLICY).status_code == 401
    own = signin(env)
    default = client.get(POLICY)
    assert default.status_code == 200 and default.headers["cache-control"] == "no-store"
    assert default.json() == {
        "tenant_id": str(env.scope.tenant_id),
        "version": 0,
        "completed_source_days": None,
        "expired_session_days": None,
        "revoked_credential_days": None,
        "heartbeat_diagnostics_days": None,
        "closed_investigation_days": None,
        "positive_evidence_days": None,
        "configuration_revision_days": None,
        "archived_device_days": None,
        "completed_source_identity_days": None,
        "dns_observation_days": None,
        "passive_identity_days": None,
        "external_import_days": None,
        "approved_by": None,
        "approved_at": None,
        "rationale": None,
    }
    headers = mutation_headers(own)
    body = {
        "version": 0,
        "completed_source_days": 30,
        "rationale": "Reviewed synthetic source metadata retention",
    }
    for bad_headers in (
        {"Origin": headers["Origin"]},
        {**headers, "Origin": "https://unapproved.invalid"},
    ):
        assert client.patch(POLICY, json=body, headers=bad_headers).status_code == 403
    r = client.patch(POLICY, json={**body, "completed_source_days": True}, headers=headers)
    assert r.status_code == 422
    r = client.patch(POLICY, content=b" " * 4097, headers=headers)
    assert r.status_code == 413
    assert client.get(POLICY).json() == default.json()

    updated = client.patch(POLICY, json=body, headers=headers)
    assert updated.status_code == 200, updated.text
    assert updated.json()["version"] == 1
    assert updated.json()["approved_by"] == str(env.ids["admin"])
    assert client.patch(POLICY, json=body, headers=headers).json()["error"]["code"] == (
        "version_conflict"
    )
    assert client.get("/api/v1/settings").json()["boundaries"]["retention"] == (
        "source_retention_enabled"
    )
    disabled = client.patch(
        POLICY, json={**body, "version": 1, "completed_source_days": None}, headers=headers
    )
    assert disabled.status_code == 200 and disabled.json()["version"] == 2
    for role in ("viewer", "analyst"):
        role_headers = mutation_headers(signin(env, role))
        assert client.get(POLICY).status_code == 403
        assert client.patch(POLICY, json=body, headers=role_headers).status_code == 403
        assert client.get(CANDIDATES).status_code == 403
        context = client.get("/api/v1/workspace/context").json()
        assert context["boundaries"]["retention"] == "source_retention_disabled"
        assert "rationale" not in context and "approved_by" not in context
    signin(env, "foreign", tenant="lab-b")
    assert client.get(POLICY).json() == {
        **default.json(),
        "tenant_id": str(env.foreign_scope.tenant_id),
    }


def test_approved_source_runs_within_worker_budget_and_can_retry(mature_source):
    env, source, completion = mature_source
    auth, source_id = env.auth, source["id"]
    client = auth.client
    headers = mutation_headers(signin(auth))
    candidate = f"{CANDIDATES}/{source_id}"
    second = ready(env, simulation_run_id=str(uuid4()))
    first_page = client.get(CANDIDATES, params={"limit": "1"}).json()
    assert first_page["tenant_id"] == str(auth.scope.tenant_id)
    next_page = client.get(
        CANDIDATES, params={"after": first_page["next_after"], "limit": "1"}
    ).json()
    assert next_page["next_after"] is None
    assert {
        first_page["items"][0]["source_session_id"],
        next_page["items"][0]["source_session_id"],
    } == {source_id, second["id"]}
    for suffix in ("?limit=1.0", "?limit=101", "?limit=1&limit=2", "?tenant_id=foo"):
        assert client.get(CANDIDATES + suffix).status_code == 422
    assert client.get(candidate + "?extra=x").status_code == 422
    eligible = client.get(candidate).json()
    assert (eligible["reason"], eligible["policy_version"], eligible["completion_id"]) == (
        "eligible",
        1,
        completion["id"],
    )
    assert client.get(f"{CANDIDATES}/{second['id']}").json()["reason"] == "source_incomplete"
    intent = {"operation_id": str(uuid4()), "source_session_id": source_id, "policy_version": 1}
    assert client.post(RUNS, json=intent).status_code == 403
    assert (
        client.post(RUNS, json={**intent, "policy_version": 2}, headers=headers).json()["error"][
            "code"
        ]
        == "version_conflict"
    )
    response = client.post(RUNS, json=intent, headers=headers)
    assert response.status_code == 200, response.text
    run = response.json()
    assert run["id"] == intent["operation_id"] and run["version"] == "1"
    assert run["state"] == "pending" and run["phase"] == 0
    assert set(run["counts"].values()) == {"0"}
    assert "lease_token" not in run and "lease_until" not in run
    assert client.post(RUNS, json=intent, headers=headers).json() == run
    assert client.get(candidate).json()["reason"] == "already_expired"
    assert (
        next(
            item
            for item in client.get(CANDIDATES).json()["items"]
            if item["source_session_id"] == source_id
        )["run_id"]
        == run["id"]
    )
    machine = client.get(f"/api/v1/sensor/source-sessions/{source_id}", headers=bearer(env))
    assert machine.status_code == 410 and machine.json()["error"]["code"] == "source_expired"
    assert [item["source_session_id"] for item in client.get("/api/v1/events").json()["items"]] == [
        second["id"]
    ]

    run_path = f"{RUNS}/{run['id']}"
    retry_path = f"{run_path}/retry"
    for role, tenant, expected in (
        ("viewer", "lab-a", 403),
        ("analyst", "lab-a", 403),
        ("foreign", "lab-b", 404),
    ):
        denied = mutation_headers(signin(auth, role, tenant=tenant))
        assert client.get(candidate).status_code == expected
        assert client.get(run_path).status_code == expected
        assert client.post(RUNS, json=intent, headers=denied).status_code == expected
        assert (
            client.post(retry_path, json={"expected_version": "1"}, headers=denied).status_code
            == expected
        )
    assert client.get(CANDIDATES).json()["items"] == []

    headers = mutation_headers(signin(auth))
    # Advance one real detection action while the approved retention job is available.
    detection = run_batch(auth.engine, auth.clock, max_jobs=1, queue_offset=0)
    assert detection.actions == 1 and client.get(run_path).json() == run
    # Exercise the worker's actual attempt-exhaustion and operator retry path.
    with transaction(auth.engine) as db:
        row = db.get(RetentionRun, (auth.scope.tenant_id, UUID(run["id"])))
        row.attempts = 10
    exhausted = run_batch(auth.engine, auth.clock, max_jobs=1, queue_offset=4)
    assert (exhausted.actions, exhausted.failed, exhausted.status) == (1, 1, "attention_required")
    failed = client.get(run_path).json()
    assert failed["state"] == "failed" and failed["error_code"] == "lease_attempts_exhausted"
    assert (
        client.post(retry_path, json={"expected_version": run["version"]}, headers=headers).json()[
            "error"
        ]["code"]
        == "version_conflict"
    )
    assert client.post(retry_path, json={"expected_version": failed["version"]}).status_code == 403
    assert (
        client.post(
            retry_path, json={"expected_version": int(failed["version"])}, headers=headers
        ).status_code
        == 422
    )
    retried = client.post(retry_path, json={"expected_version": failed["version"]}, headers=headers)
    assert retried.status_code == 200 and retried.json()["attempts"] == 0
    assert retried.json()["fenced_at"] == failed["fenced_at"]

    for phase in range(1, 10):
        result = run_batch(auth.engine, auth.clock, max_jobs=1, queue_offset=4)
        assert result.actions == 1 and result.failed == 0
        current = client.get(run_path).json()
        assert current["phase"] == phase
    assert current["state"] == "done" and current["finished_at"] is not None
    assert current["counts"]["events_removed"] == "1"
    assert result.supported_outstanding > 0  # Other source detection work remains.
    assert client.get(candidate).json()["reason"] == "already_expired"
