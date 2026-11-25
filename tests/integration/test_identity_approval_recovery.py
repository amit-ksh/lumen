"""Verify identity approval coverage through the live PostgreSQL recovery boundary."""

from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from mediguard_api.db import transaction
from mediguard_api.detection.__main__ import run_batch
from mediguard_api.inventory.models import MappingRevision
from mediguard_api.retention import recovery
from mediguard_api.retention.models import IdentityRetentionApproval, RetentionPolicyRevision
from mediguard_api.retention.recovery_record import RecoveryBlocked, read_record
from mediguard_api.sources.models import SourceCompletion
from sqlalchemy import delete

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_identity_retention_binding import digest
from tests.integration.test_identity_retention_policy import DEVICE, SOURCE, patch_policy
from tests.integration.test_identity_retention_review import PATH
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_retention_api import RUNS
from tests.integration.test_retention_eligibility import mature_source as mature_source
from tests.integration.test_retention_storage import source_storage as source_storage

pytestmark = pytest.mark.postgres


def _device_ready(inventory_env):
    env = inventory_env.auth
    device = inventory_env.device["id"]
    headers = mutation_headers(inventory_env.info)
    assert patch_policy(env, headers, 0, **{DEVICE: 1}).status_code == 200
    archived = env.client.post(
        f"/api/v1/devices/{device}/archive",
        headers=headers,
        json={"version": 1, "rationale": "Archive fictional inventory for recovery review"},
    )
    assert archived.status_code == 200
    env.clock.now += timedelta(days=1)
    return env, f"{PATH}/device/{device}", mutation_headers(signin(env))


def _source_ready(mature_source):
    sensor, source, _ = mature_source
    env = sensor.auth
    headers = mutation_headers(signin(env))
    assert patch_policy(env, headers, 1, **{SOURCE: 1}).status_code == 200
    approved = env.client.post(
        RUNS,
        headers=headers,
        json={
            "operation_id": str(uuid4()),
            "source_session_id": source["id"],
            "policy_version": 2,
        },
    )
    assert approved.status_code == 200
    run_path = f"{RUNS}/{approved.json()['id']}"
    for phase in range(1, 10):
        batch = run_batch(env.engine, env.clock, max_jobs=1, queue_offset=4)
        assert batch.actions == 1 and batch.failed == 0
        current = fetch(env.client, run_path)
        assert current["phase"] == phase
    assert current["state"] == "done"
    return env, f"{PATH}/source/{source['id']}", headers


def _approve(env, path, headers):
    reviewed = fetch(env.client, path)
    response = env.client.post(
        f"{path}/approval",
        headers=headers,
        json={
            "operation_id": str(uuid4()),
            "confirm_approval": True,
            "policy_version": reviewed["timing"]["policy_version"],
            "review_sha256": digest(reviewed),
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _verify_approval(env, path, headers):
    with recovery.snapshot(env.engine) as prior:
        legacy = recovery.capture_record(prior)
        assert legacy.version == 9 and recovery.check_record(legacy, prior).tenant_count == 2
        receipt = _approve(env, path, headers)
        with recovery.snapshot(env.engine) as current, recovery.snapshot(env.engine) as matching:
            captured = recovery.capture_record(current)
            assert captured.version == 14
            assert sorted(entry.identity_approval_count for entry in captured.tenants) == [0, 1]
            encoded = captured.canonical_bytes()
            for field in ("id", "identity_id", "review_sha256"):
                assert receipt[field].encode() not in encoded
            verified = read_record(encoded, sha256(encoded).hexdigest())
            assert recovery.check_record(verified, matching).identity_approval_count == 1
            assert recovery.check_coverage(current, matching).identity_approval_count == 1
            with pytest.raises(RecoveryBlocked, match="^missing_identity_approval$"):
                recovery.check_coverage(current, prior)
            with pytest.raises(RecoveryBlocked, match="^missing_identity_approval$"):
                recovery.check_record(verified, prior)
            with pytest.raises(RecoveryBlocked, match="^identity_approval_record_required$"):
                recovery.check_record(legacy, current)
    return receipt


def test_device_approval_recovery_matches_exact_receipt_and_refuses_earlier_copy(inventory_env):
    _verify_approval(*_device_ready(inventory_env))


def test_source_approval_recovery_preserves_finalized_clock_and_fenced_lineage(mature_source):
    env, path, headers = _source_ready(mature_source)
    _verify_approval(env, path, headers)
    with recovery.snapshot(env.engine) as reference:
        trusted = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            completion = session.get(SourceCompletion, UUID(mature_source[2]["id"]))
            assert completion is not None
            completion.facts_sha256 = "f" * 64
        with recovery.snapshot(env.engine) as candidate:
            _assert_refused(reference, trusted, candidate, "identity_approval_mismatch")


def _assert_refused(reference, trusted, candidate, code):
    with pytest.raises(RecoveryBlocked, match=f"^{code}$"):
        recovery.check_coverage(reference, candidate)
    with pytest.raises(RecoveryBlocked, match=f"^{code}$"):
        recovery.check_record(trusted, candidate)


@pytest.mark.parametrize(
    "damage", ["missing_receipt", "changed_receipt", "mapping", "original_policy"]
)
def test_device_approval_recovery_refuses_incomplete_or_changed_retained_facts(
    inventory_env, damage
):
    env, path, headers = _device_ready(inventory_env)
    receipt = _approve(env, path, headers)
    tenant = env.scope.tenant_id
    assert patch_policy(env, headers, 1, **{DEVICE: None}).status_code == 200
    with recovery.snapshot(env.engine) as reference:
        trusted = recovery.capture_record(reference)
        assert trusted.version == 14
        with transaction(env.engine) as session:
            if damage == "missing_receipt":
                session.execute(
                    delete(IdentityRetentionApproval).where(
                        IdentityRetentionApproval.tenant_id == tenant,
                        IdentityRetentionApproval.id == UUID(receipt["id"]),
                    )
                )
            elif damage == "changed_receipt":
                row = session.get(IdentityRetentionApproval, (tenant, UUID(receipt["id"])))
                assert row is not None
                row.review_sha256 = "0" * 64
            elif damage == "original_policy":
                policy = session.get(RetentionPolicyRevision, (tenant, receipt["policy_version"]))
                assert policy is not None
                policy.rationale = "Changed original synthetic approval policy rationale"
            else:
                revision = session.get(MappingRevision, UUID(inventory_env.revision["id"]))
                assert revision is not None
                revision.rationale = "Changed retained synthetic mapping rationale"
        with recovery.snapshot(env.engine) as candidate:
            code = (
                "missing_identity_approval"
                if damage == "missing_receipt"
                else "identity_approval_mismatch"
            )
            _assert_refused(reference, trusted, candidate, code)
