"""Verify tenant-scoped identity dependency review through the installed API."""

from uuid import uuid4

import pytest
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_investigation_recovery import (
    retired_failure_window as retired_failure_window,
)
from tests.integration.test_positive_evidence_review import path as positive_path
from tests.integration.test_positive_evidence_timing import timing_case as timing_case
from tests.integration.test_positive_expiry_approval import approve, intent
from tests.integration.test_positive_expiry_storage import approval_scope as approval_scope
from tests.integration.test_retention_api import RUNS
from tests.integration.test_retention_eligibility import mature_source as mature_source
from tests.integration.test_retention_storage import source_storage as source_storage
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres
PATH = "/api/v1/retention-identities"
DISABLED = {
    "status": "policy_disabled",
    "policy_version": 0,
    "retention_days": None,
    "age_basis_at": None,
    "review_after": None,
}


def audit_count(env):
    with transaction(env.engine) as session:
        checked = verify_chain(session, env.scope)
        assert checked.valid
        return checked.checked_count


def test_archived_device_keeps_mapping_and_other_devices_baseline_peer_pin(inventory_env):
    env = inventory_env
    auth, device = env.auth, env.device["id"]
    path = f"{PATH}/device/{device}"
    before = fetch(auth.client, path)
    assert before == {
        "tenant_id": str(auth.scope.tenant_id),
        "identity_id": device,
        "kind": "device",
        "state": "active",
        "timing": DISABLED,
        "binding": {"status": "awaiting_timing", "review_sha256": None},
        "approval": {"status": "ineligible", "latest_id": None, "matching_id": None},
        "retained_dependencies": ["mapping_history", "audit_history"],
    }

    headers = mutation_headers(env.info)
    other = auth.client.post(
        "/api/v1/devices",
        headers=headers,
        json={"asset_tag": "DEP-PEER", "name": "Synthetic peer owner", "profile": "other"},
    )
    assert other.status_code == 201
    published = auth.client.post(
        f"/api/v1/devices/{other.json()['id']}/baseline/revisions",
        headers=headers,
        params={"capture_segment_id": env.segment["id"]},
        json={
            "expected_version": 0,
            "rationale": "Reviewed fictional peer relationship",
            "peers": [{"address": "192.0.2.10", "peer_device_id": device}],
            "services": [],
        },
    )
    assert published.status_code == 201
    archived = auth.client.post(
        f"/api/v1/devices/{device}/archive",
        headers=headers,
        json={"version": 1, "rationale": "Archive synthetic inventory record"},
    )
    assert archived.status_code == 200
    count = audit_count(auth)
    reviewed = fetch(auth.client, path)
    assert reviewed == {
        **before,
        "state": "archived",
        "retained_dependencies": ["mapping_history", "baseline_peer", "audit_history"],
    }
    assert fetch(auth.client, path) == reviewed
    assert audit_count(auth) == count
    assert "rationale" not in reviewed and "name" not in reviewed


def test_identity_review_rejects_cross_tenant_and_non_admin_requests(inventory_env, sensor_env):
    auth = inventory_env.auth
    source = register(sensor_env).json()["source"]
    resources = {"device": inventory_env.device["id"], "source": source["id"]}
    auth.client.cookies.clear()
    for kind, identifier in resources.items():
        assert auth.client.get(f"{PATH}/{kind}/{identifier}").status_code == 401
    for role, tenant, status in (
        ("viewer", "lab-a", 403),
        ("analyst", "lab-a", 403),
        ("foreign", "lab-b", 404),
        ("admin", "lab-a", 200),
    ):
        signin(auth, role, tenant=tenant)
        for kind, identifier in resources.items():
            path = f"{PATH}/{kind}/{identifier}"
            response = auth.client.get(path)
            assert response.status_code == status
            if status == 200:
                assert response.headers["cache-control"] == "no-store"
                assert response.json()["identity_id"] == identifier
                assert (
                    auth.client.get(
                        path, params={"tenant_id": str(auth.foreign_scope.tenant_id)}
                    ).status_code
                    == 422
                )
                assert auth.client.get(f"{PATH}/{kind}/{uuid4()}").status_code == 404
    assert auth.client.get(f"{PATH}/sensor/{source['id']}").status_code == 422
    assert auth.client.get(f"{PATH}/source/not-a-uuid").status_code == 422
    assert auth.client.delete(f"{PATH}/source/{source['id']}").status_code == 405


def test_completed_source_keeps_receipts_and_evidence_when_replay_is_fenced(mature_source):
    env, source, _ = mature_source
    auth = env.auth
    info = signin(auth)
    path = f"{PATH}/source/{source['id']}"
    assert fetch(auth.client, path) == {
        "tenant_id": str(auth.scope.tenant_id),
        "identity_id": source["id"],
        "kind": "source",
        "state": "completion_recorded",
        "timing": {**DISABLED, "policy_version": 1},
        "binding": {"status": "awaiting_timing", "review_sha256": None},
        "approval": {"status": "ineligible", "latest_id": None, "matching_id": None},
        "retained_dependencies": [
            "completion",
            "ingest_batch",
            "event_evidence",
            "source_clock",
            "evaluation_work",
            "audit_history",
        ],
    }
    intent = {"operation_id": str(uuid4()), "source_session_id": source["id"], "policy_version": 1}
    assert auth.client.post(RUNS, json=intent, headers=mutation_headers(info)).status_code == 200
    count = audit_count(auth)
    fenced = fetch(auth.client, path)
    assert fenced["state"] == "replay_fenced"
    assert {
        "retention_run",
        "completion",
        "event_evidence",
        "ingest_batch",
        "audit_history",
    } <= set(fenced["retained_dependencies"])
    assert audit_count(auth) == count


def test_positive_expiry_fence_still_reports_existing_source_evidence(approval_scope, sensor_env):
    env, values, _, _ = approval_scope
    source = {"id": str(values["review_source_id"])}
    path = f"{PATH}/source/{source['id']}"
    before = fetch(env.client, path)
    assert before["state"] == "completion_recorded"
    timing = fetch(env.client, positive_path(source))["timing"]
    approve(sensor_env, source, intent(timing))
    after = fetch(env.client, path)
    assert after["state"] == "replay_fenced"
    assert {"event_evidence", "completion", "positive_expiry"} <= set(
        after["retained_dependencies"]
    )
