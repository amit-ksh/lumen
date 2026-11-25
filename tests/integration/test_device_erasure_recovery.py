"""Check exact recovery of an approved archived device after its content is cleared."""

from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.service import (
    DEVICE_ERASURE_ACTION,
    DEVICE_ERASURE_RESOURCE,
    AuditActor,
    AuditMetadata,
    append_audit,
)
from mediguard_api.db import transaction
from mediguard_api.inventory.models import Device, MappingRevision
from mediguard_api.retention import recovery
from mediguard_api.retention.models import DeviceErasure
from mediguard_api.retention.recovery_record import RecoveryBlocked, RecoveryRecord, read_record

from tests.integration.test_identity_approval_recovery import (
    _approve,
    _assert_refused,
    _device_ready,
)
from tests.integration.test_identity_retention_approval import RECEIPTS
from tests.integration.test_investigation_reads import fetch

pytestmark = pytest.mark.postgres


def _erase(env, headers, approval):
    target = f"{RECEIPTS}/{approval['id']}/erasure"
    plan = fetch(env.client, target)
    operation_id = str(uuid4())
    result = env.client.post(
        target,
        headers=headers,
        json={
            "operation_id": operation_id,
            "confirm_erasure": True,
            "plan_sha256": plan["plan_sha256"],
        },
    )
    assert result.status_code == 200, result.text
    receipt = result.json()
    assert receipt["id"] == operation_id
    assert receipt["device_id"] == approval["identity_id"]
    return receipt


def test_device_erasure_recovery_verifies_exact_format_15_over_intact_prefix(inventory_env):
    env, path, headers = _device_ready(inventory_env)
    approval = _approve(env, path, headers)
    with recovery.snapshot(env.engine) as before:
        legacy = recovery.capture_record(before)
        assert legacy.version == 14
        legacy_bytes = legacy.canonical_bytes()
        assert b"device_erasure" not in legacy_bytes
        assert recovery.check_record(legacy, before).identity_approval_count == 1

        receipt = _erase(env, headers, approval)
        assert fetch(env.client, f"/api/v1/retention-device-erasures/{receipt['id']}") == receipt
        with recovery.snapshot(env.engine) as current, recovery.snapshot(env.engine) as restored:
            captured = recovery.capture_record(current)
            assert captured.version == 15
            assert sorted(entry.device_erasure_count for entry in captured.tenants) == [0, 1]
            encoded = captured.canonical_bytes()
            for reference in (
                receipt["id"],
                receipt["device_id"],
                receipt["plan_sha256"],
                inventory_env.device["asset_tag"],
                inventory_env.device["name"],
            ):
                assert reference.encode() not in encoded
            verified = read_record(encoded, sha256(encoded).hexdigest())
            assert recovery.check_record(verified, restored).device_erasure_count == 1
            assert recovery.check_coverage(current, restored).device_erasure_count == 1
            _assert_refused(current, verified, before, "missing_device_erasure")

            # Even the exact post-erasure audit chain cannot substitute for format 15 evidence.
            downgrade = RecoveryRecord(
                version=14,
                tenants=tuple(
                    entry.model_copy(
                        update={"device_erasure_count": None, "device_erasure_sha256": None}
                    )
                    for entry in captured.tenants
                ),
            )
            with pytest.raises(RecoveryBlocked, match="^device_erasure_record_required$"):
                recovery.check_record(downgrade, restored)
        assert recovery.capture_record(before).canonical_bytes() == legacy_bytes


@pytest.mark.parametrize("damage", ["header", "original_digest", "retained_graph"])
def test_device_erasure_recovery_refuses_modified_evidence(inventory_env, damage):
    env, path, headers = _device_ready(inventory_env)
    approval = _approve(env, path, headers)
    receipt = _erase(env, headers, approval)
    with recovery.snapshot(env.engine) as reference:
        trusted = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            if damage == "header":
                header = session.get(Device, UUID(receipt["device_id"]))
                assert header is not None
                header.updated_at += timedelta(microseconds=1)
            elif damage == "original_digest":
                row = session.get(DeviceErasure, (env.scope.tenant_id, UUID(receipt["id"])))
                assert row is not None
                row.device_sha256 = "f" * 64
            else:
                mapping = session.get(MappingRevision, UUID(inventory_env.revision["id"]))
                assert mapping is not None
                mapping.rationale = "Tampered retained synthetic mapping after device erasure"
        with recovery.snapshot(env.engine) as candidate:
            _assert_refused(reference, trusted, candidate, "device_erasure_mismatch")


def test_device_erasure_recovery_refuses_an_audit_without_matching_receipt(inventory_env):
    env, path, headers = _device_ready(inventory_env)
    approval = _approve(env, path, headers)
    _erase(env, headers, approval)
    with transaction(env.engine) as session:
        append_audit(
            session,
            env.scope,
            actor=AuditActor(actor_type="user", user_id=env.ids["admin"]),
            action=DEVICE_ERASURE_ACTION,
            resource_type=DEVICE_ERASURE_RESOURCE,
            resource_id=uuid4(),
            request_id=uuid4(),
            metadata=AuditMetadata(
                reason_code="retention_approved", device_erasure_sha256="d" * 64
            ),
        )
    with recovery.snapshot(env.engine) as candidate:
        with pytest.raises(RecoveryBlocked, match="^missing_device_erasure$"):
            recovery.capture_record(candidate)
