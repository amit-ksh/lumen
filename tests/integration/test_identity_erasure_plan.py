"""Verify an approved identity removal preview without changing retained records."""

import re
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from mediguard_api.db import transaction
from mediguard_api.inventory.models import Device
from mediguard_api.retention import purge

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_identity_retention_approval import RECEIPTS
from tests.integration.test_identity_retention_binding import digest
from tests.integration.test_identity_retention_policy import DEVICE, SOURCE, patch_policy
from tests.integration.test_identity_retention_review import PATH
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_retention_api import RUNS
from tests.integration.test_retention_eligibility import mature_source as mature_source
from tests.integration.test_retention_source_guards import domain_snapshot, request_operation
from tests.integration.test_retention_storage import source_storage as source_storage

pytestmark = pytest.mark.postgres
DEVICE_CLEAR = {"asset_tag", "name", "profile", "description", "archive_reason"}
DEVICE_PRESERVE = {"id", "tenant_id", "version", "created_at", "updated_at", "archived_at"}
SOURCE_PRESERVE = {
    "id",
    "tenant_id",
    "sensor_id",
    "capture_segment_id",
    "created_credential_id",
    "fixture_id",
    "simulation_run_id",
    "source_type",
    "provenance",
    "manifest_sha256",
    "content_sha256",
    "record_count",
    "synthetic_start_at",
    "synthetic_end_at",
    "created_at",
}
ARCHIVE_REASON = "Fictional retired inventory profile fixture"


def _approve(env, headers, kind, identity):
    review = fetch(env.client, f"{PATH}/{kind}/{identity}")
    assert review["approval"]["status"] == "ready"
    response = env.client.post(
        f"{PATH}/{kind}/{identity}/approval",
        headers=headers,
        json={
            "operation_id": str(uuid4()),
            "confirm_approval": True,
            "policy_version": review["timing"]["policy_version"],
            "review_sha256": digest(review),
        },
    )
    assert response.status_code == 200
    return response.json()


def _route(operation):
    return f"{RECEIPTS}/{operation}/erasure"


@pytest.fixture
def approved_inventory(inventory_env):
    env = inventory_env.auth
    device = inventory_env.device["id"]
    headers = mutation_headers(inventory_env.info)
    assert patch_policy(env, headers, 0, **{DEVICE: 1}).status_code == 200
    archived = env.client.post(
        f"/api/v1/devices/{device}/archive",
        headers=headers,
        json={"version": 1, "rationale": ARCHIVE_REASON},
    )
    assert archived.status_code == 200
    env.clock.now += timedelta(days=1)
    headers = mutation_headers(signin(env))
    return inventory_env, headers, _approve(env, headers, "device", device)


def _assert_plan(plan, receipt, cleared, preserved):
    assert plan == {
        "approval_id": receipt["id"],
        "tenant_id": receipt["tenant_id"],
        "kind": receipt["kind"],
        "identity_id": receipt["identity_id"],
        "policy_version": receipt["policy_version"],
        "review_sha256": receipt["review_sha256"],
        "plan_sha256": plan["plan_sha256"],
        "clear_fields": plan["clear_fields"],
        "preserved_fields": plan["preserved_fields"],
        "execution_available": receipt["kind"] == "device",
    }
    assert re.fullmatch(r"[a-f0-9]{64}", plan["plan_sha256"])
    assert plan["plan_sha256"] != plan["review_sha256"]
    assert len(plan["clear_fields"]) == len(cleared) and set(plan["clear_fields"]) == cleared
    assert len(plan["preserved_fields"]) == len(preserved)
    assert set(plan["preserved_fields"]) == preserved


def test_device_preview_is_minimal_reproducible_and_admin_owned(approved_inventory):
    fixture, headers, receipt = approved_inventory
    env = fixture.auth
    path = _route(receipt["id"])
    before = domain_snapshot(fixture)
    preview = fetch(env.client, path)
    _assert_plan(preview, receipt, DEVICE_CLEAR, DEVICE_PRESERVE)
    assert fetch(env.client, path) == preview
    assert env.client.post(path, headers=headers, json={}).status_code == 422
    assert domain_snapshot(fixture) == before
    encoded = env.client.get(path).text
    for content in (
        fixture.device["asset_tag"],
        fixture.device["name"],
        fixture.device["profile"],
        ARCHIVE_REASON,
        fixture.mapping["id"],
        fixture.revision["id"],
    ):
        assert content not in encoded

    assert env.client.get(_route(uuid4())).status_code == 404
    signin(env, "viewer")
    assert env.client.get(path).status_code == 403
    signin(env, "foreign", tenant="lab-b")
    denied = env.client.get(path)
    assert denied.status_code == 404 and denied.json()["error"]["code"] == "not_found"
    env.client.cookies.clear()
    assert env.client.get(path).status_code == 401


@pytest.mark.parametrize("drift", ["content", "policy"])
def test_preview_refuses_an_approval_for_a_changed_review(approved_inventory, drift):
    fixture, headers, receipt = approved_inventory
    env = fixture.auth
    path = _route(receipt["id"])
    fetch(env.client, path)
    if drift == "policy":
        assert patch_policy(env, headers, 1, **{DEVICE: None}).status_code == 200
    else:
        with transaction(env.engine) as db:
            row = db.get(Device, UUID(receipt["identity_id"]))
            assert row is not None and row.tenant_id == env.scope.tenant_id
            row.description = "Changed synthetic archived profile"
    before = domain_snapshot(fixture)
    rejected = env.client.get(path)
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "identity_erasure_review_changed"
    assert "Changed synthetic archived profile" not in rejected.text
    assert fetch(env.client, f"{RECEIPTS}/{receipt['id']}") == receipt
    assert domain_snapshot(fixture) == before


def test_source_preview_preserves_the_original_replay_fence(mature_source):
    fixture, source, completion = mature_source
    env = fixture.auth
    headers = mutation_headers(signin(env))
    assert patch_policy(env, headers, 1, **{SOURCE: 7}).status_code == 200
    run_id = str(uuid4())
    started = env.client.post(
        RUNS,
        headers=headers,
        json={"operation_id": run_id, "source_session_id": source["id"], "policy_version": 2},
    )
    assert started.status_code == 200
    for _ in purge.PHASES:
        assert purge.run_one(env.engine, env.scope, env.clock) == "progressed"
    run = fetch(env.client, f"{RUNS}/{run_id}")
    assert run["state"] == "done"
    receipt = _approve(env, headers, "source", source["id"])
    before = domain_snapshot(fixture)
    path = _route(receipt["id"])
    preview = fetch(env.client, path)
    _assert_plan(preview, receipt, set(), SOURCE_PRESERVE)
    assert fetch(env.client, path) == preview
    encoded = env.client.get(path).text
    for field in ("fixture_id", "manifest_sha256", "content_sha256"):
        assert source[field] not in encoded
    for operation in ("register", "source", "completion"):
        response = request_operation(fixture, source, completion, operation)
        assert response.status_code == 410 and response.json()["error"]["code"] == "source_expired"
    assert fetch(env.client, f"{RUNS}/{run_id}") == run
    assert domain_snapshot(fixture) == before
