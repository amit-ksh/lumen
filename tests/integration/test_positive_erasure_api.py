"""Positive evidence removal carries separate exact administrative consent."""

from uuid import uuid4

import pytest

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_identity_retention_binding import digest
from tests.integration.test_identity_retention_policy import SOURCE, patch_policy
from tests.integration.test_identity_retention_review import PATH
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_evidence_review import path
from tests.integration.test_positive_evidence_timing import timing_case as timing_case
from tests.integration.test_positive_expiry_approval import approve, intent
from tests.integration.test_positive_expiry_storage import approval_scope as approval_scope

pytestmark = pytest.mark.postgres


def test_erasures_require_exact_admin_consent_and_expose_durable_progress(
    approval_scope, sensor_env
):
    from mediguard_api.detection.__main__ import POSITIVE_ERASURE_QUEUE, run_batch

    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    expiry = approve(sensor_env, source, intent(fetch(env.client, path(source))["timing"]))
    target = f"/api/v1/retention-positive-expiries/{expiry.id}/erasure"

    for role, tenant, status in (
        ("analyst", "lab-a", 403),
        ("viewer", "lab-a", 403),
        ("foreign", "lab-b", 404),
    ):
        headers = mutation_headers(signin(env, role, tenant=tenant))
        assert env.client.get(target).status_code == status
        denied = env.client.post(
            target,
            headers=headers,
            json={
                "operation_id": str(uuid4()),
                "plan_sha256": "0" * 64,
                "confirm_erasure": True,
            },
        )
        assert denied.status_code == status

    headers = mutation_headers(signin(env))
    review = fetch(env.client, target)
    assert review["status"] == "review_ready"
    assert review["tenant_id"] == str(env.scope.tenant_id)
    assert review["expiry_id"] == str(expiry.id)
    assert len(review["phases"]) == 12 and review["phases"][0]["table"] == "alert_matches"
    assert all(
        isinstance(phase["rows"], str) and phase["rows"].isdigit() for phase in review["phases"]
    )
    payload = {
        "operation_id": str(uuid4()),
        "plan_sha256": review["plan_sha256"],
        "confirm_erasure": True,
    }
    assert env.client.post(target, json=payload).status_code == 403
    rejected = env.client.post(target, headers=headers, json=payload | {"confirm_erasure": 1})
    assert rejected.status_code == 422
    stale = env.client.post(target, headers=headers, json=payload | {"plan_sha256": "0" * 64})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "erasure_review_conflict"
    assert fetch(env.client, target) == review

    accepted = env.client.post(target, headers=headers, json=payload)
    assert accepted.status_code == 200, accepted.text
    receipt = accepted.json()
    assert receipt["id"] == payload["operation_id"]
    waiting = fetch(env.client, target)
    assert waiting["status"] == "authorized"
    assert waiting["operation_id"] == receipt["id"] and waiting["step"] == 0
    assert waiting["plan_sha256"] == payload["plan_sha256"]

    policy = fetch(env.client, "/api/v1/retention-policy")
    changed = patch_policy(env, headers, policy["version"], **{SOURCE: 1})
    assert changed.status_code == 200
    identity_path = f"{PATH}/source/{source['id']}"
    identity_operation = str(uuid4())

    def approve_identity():
        reviewed = fetch(env.client, identity_path)
        assert reviewed["timing"]["status"] == "age_reached"
        return env.client.post(
            f"{identity_path}/approval",
            headers=headers,
            json={
                "operation_id": identity_operation,
                "confirm_approval": True,
                "policy_version": changed.json()["version"],
                "review_sha256": digest(reviewed),
            },
        )

    before_removal = approve_identity()
    assert before_removal.status_code == 409
    assert before_removal.json()["error"]["code"] == "identity_not_eligible"

    first = run_batch(env.engine, env.clock, max_jobs=1, queue_offset=POSITIVE_ERASURE_QUEUE)
    assert first.actions == 1
    running = fetch(env.client, target)
    assert running["status"] == "deleting" and running["step"] == 1
    assert (
        running["completed_phases"] == 1 and running["removed_rows"] == review["phases"][0]["rows"]
    )

    final = run_batch(env.engine, env.clock)
    assert final.status == "idle_supported"
    completed = fetch(env.client, target)
    assert completed["status"] == "completed" and completed["completed_phases"] == 12
    assert completed["operation_id"] == receipt["id"]
    assert int(completed["removed_rows"]) == sum(int(phase["rows"]) for phase in review["phases"])
    approved_identity = approve_identity()
    assert approved_identity.status_code == 200, approved_identity.text
    assert approved_identity.json()["id"] == identity_operation
    plan = fetch(env.client, f"/api/v1/retention-identity-approvals/{identity_operation}/erasure")
    assert plan["approval_id"] == identity_operation and plan["identity_id"] == source["id"]
    assert plan["kind"] == "source" and plan["clear_fields"] == []
    assert plan["execution_available"] is False
    assert {"fixture_id", "content_sha256", "manifest_sha256"} <= set(plan["preserved_fields"])
    assert fetch(env.client, target) == completed
    assert fetch(env.client, identity_path)["state"] == "replay_fenced"
    same = env.client.post(target, headers=mutation_headers(signin(env)), json=payload)
    assert same.status_code == 200 and same.json() == receipt
    competing = env.client.post(
        target, headers=mutation_headers(signin(env)), json=payload | {"operation_id": str(uuid4())}
    )
    assert competing.status_code == 409
    assert competing.json()["error"]["code"] == "erasure_already_authorized"
