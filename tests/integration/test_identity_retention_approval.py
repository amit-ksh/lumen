"""Exercise exact administrator consent through the retention HTTP API."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.detection.__main__ import run_batch
from mediguard_api.retention.models import IdentityRetentionApproval

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_identity_retention_binding import digest
from tests.integration.test_identity_retention_policy import DEVICE, SOURCE, patch_policy
from tests.integration.test_identity_retention_review import PATH
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_retention_api import RUNS
from tests.integration.test_retention_eligibility import mature_source as mature_source
from tests.integration.test_retention_storage import source_storage as source_storage

pytestmark = pytest.mark.postgres
RECEIPTS = "/api/v1/retention-identity-approvals"


def test_archived_identity_approval_binds_age_intent_authority_and_retry(inventory_env):
    env = inventory_env.auth
    identity_id = inventory_env.device["id"]
    path = f"{PATH}/device/{identity_id}"
    headers = mutation_headers(inventory_env.info)
    assert patch_policy(env, headers, 0, **{DEVICE: 1}).status_code == 200
    archive = env.client.post(
        f"/api/v1/devices/{identity_id}/archive",
        headers=headers,
        json={"version": 1, "rationale": "Archive fictional identity for retention review"},
    )
    assert archive.status_code == 200
    reviewed = fetch(env.client, path)
    assert reviewed["approval"] == {"status": "ineligible", "latest_id": None, "matching_id": None}
    intent = {
        "operation_id": str(uuid4()),
        "confirm_approval": True,
        "policy_version": reviewed["timing"]["policy_version"],
        "review_sha256": digest(reviewed),
    }
    approve = f"{path}/approval"
    receipt = f"{RECEIPTS}/{intent['operation_id']}"
    early = env.client.post(approve, headers=headers, json=intent)
    assert early.status_code == 409 and early.json()["error"]["code"] == "identity_not_eligible"
    assert env.client.get(receipt).status_code == 404

    env.clock.now += timedelta(days=1)
    headers = mutation_headers(signin(env))
    assert env.client.post(approve, json=intent).status_code == 403
    for invalid in (False, 1, "true"):
        bad = env.client.post(
            approve, headers=headers, json={**intent, "confirm_approval": invalid}
        )
        assert bad.status_code == 422
    stale = env.client.post(approve, headers=headers, json={**intent, "review_sha256": "0" * 64})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "review_conflict"

    assert fetch(env.client, path)["approval"]["status"] == "ready"
    approved = env.client.post(approve, headers=headers, json=intent)
    assert approved.status_code == 200, approved.text
    result = approved.json()
    assert result["id"] == intent["operation_id"] and result["identity_id"] == identity_id
    assert result["review_sha256"] == intent["review_sha256"]
    assert fetch(env.client, receipt) == result
    current = fetch(env.client, path)
    assert digest(current) == intent["review_sha256"]
    assert current["approval"] == {
        "status": "approved",
        "latest_id": result["id"],
        "matching_id": result["id"],
    }
    duplicate = env.client.post(
        approve, headers=headers, json={**intent, "operation_id": str(uuid4())}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "review_already_approved"

    audit = fetch(
        env.client,
        f"/api/v1/audit-events?action=retention.identity_approved&resource_id={result['id']}",
    )
    assert len(audit["items"]) == 1
    record = audit["items"][0]
    assert record["resource_type"] == "identity_retention_approval"
    assert len(record["metadata"]["identity_approval_sha256"]) == 64
    assert record["actor_id"] == result["approved_by"]
    assert patch_policy(env, headers, 1, **{DEVICE: None}).status_code == 200
    assert env.client.post(approve, headers=headers, json=intent).json() == result
    assert fetch(env.client, path)["approval"] == {
        "status": "ineligible",
        "latest_id": result["id"],
        "matching_id": None,
    }
    assert patch_policy(env, headers, 2, **{DEVICE: 1}).status_code == 200
    fresh = fetch(env.client, path)
    assert fresh["approval"] == {"status": "ready", "latest_id": result["id"], "matching_id": None}
    newer_id = "00000000-0000-4000-8000-000000000001"
    newer = env.client.post(
        approve,
        headers=headers,
        json={
            **intent,
            "policy_version": 3,
            "operation_id": newer_id,
            "review_sha256": digest(fresh),
        },
    )
    assert newer.status_code == 200
    assert newer.json()["approved_at"] == result["approved_at"]
    assert patch_policy(env, headers, 3, **{DEVICE: None}).status_code == 200
    assert fetch(env.client, path)["approval"] == {
        "status": "ineligible",
        "latest_id": newer_id,
        "matching_id": None,
    }
    for role, tenant, expected in (("analyst", "lab-a", 403), ("foreign", "lab-b", 404)):
        headers = mutation_headers(signin(env, role, tenant=tenant))
        assert env.client.get(receipt).status_code == expected
        assert env.client.post(approve, headers=headers, json=intent).status_code == expected


def test_source_approval_requires_completed_cleanup_and_keeps_replay_fence(mature_source):
    fixture, source, _ = mature_source
    env, identity_id = fixture.auth, source["id"]
    headers = mutation_headers(signin(env))
    assert patch_policy(env, headers, 1, **{SOURCE: 7}).status_code == 200
    path = f"{PATH}/source/{identity_id}"
    operation = str(uuid4())

    def approve():
        review = fetch(env.client, path)
        assert review["timing"]["status"] == "age_reached"
        return env.client.post(
            f"{path}/approval",
            headers=headers,
            json={
                "operation_id": operation,
                "confirm_approval": True,
                "policy_version": 2,
                "review_sha256": digest(review),
            },
        )

    assert approve().json()["error"]["code"] == "identity_not_eligible"
    started = env.client.post(
        RUNS,
        headers=headers,
        json={"operation_id": str(uuid4()), "source_session_id": identity_id, "policy_version": 2},
    )
    assert started.status_code == 200
    assert fetch(env.client, path)["state"] == "replay_fenced"
    assert approve().json()["error"]["code"] == "identity_not_eligible"
    for _ in range(9):
        result = run_batch(env.engine, env.clock, max_jobs=1, queue_offset=4)
        assert result.actions == 1 and result.failed == 0
    assert fetch(env.client, f"{RUNS}/{started.json()['id']}")["state"] == "done"
    approved = approve()
    assert approved.status_code == 200, approved.text
    assert fetch(env.client, f"{RECEIPTS}/{operation}") == approved.json()
    reviewed = fetch(env.client, path)
    assert reviewed["state"] == "replay_fenced"
    assert {"completion", "source_clock", "retention_run"} <= set(reviewed["retained_dependencies"])

    with pytest.raises(
        RuntimeError, match="Identity approval history requires a recovery decision"
    ):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0041_identity_retention")
    with transaction(env.engine) as db:
        approval = db.get(IdentityRetentionApproval, (env.scope.tenant_id, UUID(operation)))
        assert approval is not None
        approval.review_sha256 = "f" * 64
    rejected = env.client.get(f"{RECEIPTS}/{operation}")
    assert rejected.status_code == 503
    assert rejected.json()["error"]["code"] == "identity_approval_unavailable"


def test_empty_approval_migration_round_trip(auth_env):
    with auth_env.engine.begin() as connection:
        config = migration_config(connection)
        command.downgrade(config, "0041_identity_retention")
        command.upgrade(config, MIGRATION_HEAD)
        command.check(config)
