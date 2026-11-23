"""Verify exact configuration approval history in live PostgreSQL snapshots."""

from datetime import datetime, timedelta
from hashlib import sha256
from ipaddress import ip_address
from uuid import UUID

import pytest
from mediguard_api.baselines.models import BaselinePeer, BaselineRevision
from mediguard_api.db import transaction
from mediguard_api.inventory.models import MappingRevision
from mediguard_api.retention import recovery
from mediguard_api.retention.models import ConfigurationRetentionApproval, RetentionPolicyRevision
from mediguard_api.retention.recovery_record import RecoveryBlocked, read_record
from sqlalchemy import delete, select, update

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_configuration_retention_approval import (
    create_shadowed_revision,
    intent,
)

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("kind", ["baseline", "mapping"])
def test_configuration_approval_recovery_matches_exact_receipt_and_legacy_prefix(sensor_env, kind):
    env, path, revision, timing, _ = create_shadowed_revision(sensor_env, kind)
    env.clock.now = datetime.fromisoformat(timing["review_after"])
    headers = mutation_headers(signin(env))

    with recovery.snapshot(env.engine) as prior:
        legacy = recovery.capture_record(prior)
        assert legacy.version == 9 and recovery.check_record(legacy, prior).tenant_count == 2
        response = env.client.post(path + "/approval", headers=headers, json=intent(timing))
        assert response.status_code == 200
        operation = response.json()["id"]
        with recovery.snapshot(env.engine) as current, recovery.snapshot(env.engine) as matching:
            captured = recovery.capture_record(current)
            assert captured.version == 12
            assert sorted(entry.configuration_approval_count for entry in captured.tenants) == [
                0,
                1,
            ]
            content = captured.canonical_bytes()
            assert operation.encode() not in content and str(revision).encode() not in content
            verified = read_record(content, sha256(content).hexdigest())
            assert recovery.check_record(verified, matching).configuration_approval_count == 1
            assert recovery.check_coverage(current, matching).configuration_approval_count == 1
            for check in (
                lambda: recovery.check_coverage(current, prior),
                lambda: recovery.check_record(verified, prior),
            ):
                with pytest.raises(RecoveryBlocked, match="^missing_configuration_approval$"):
                    check()
            with pytest.raises(RecoveryBlocked, match="^configuration_approval_record_required$"):
                recovery.check_record(legacy, current)


@pytest.mark.parametrize(
    "kind,damage",
    [
        ("baseline", "changed_receipt"),
        ("mapping", "missing_receipt"),
        ("baseline", "changed_publication"),
        ("mapping", "changed_publication"),
        ("mapping", "changed_policy"),
        ("baseline", "changed_successor"),
        ("baseline", "changed_peer"),
    ],
)
def test_configuration_recovery_rejects_missing_or_changed_retained_facts(sensor_env, kind, damage):
    env, path, revision, timing, _ = create_shadowed_revision(sensor_env, kind)
    tenant = env.scope.tenant_id
    env.clock.now = datetime.fromisoformat(timing["review_after"])
    approved = env.client.post(
        path + "/approval", headers=mutation_headers(signin(env)), json=intent(timing)
    )
    assert approved.status_code == 200
    receipt = approved.json()
    identifier, parent_id = UUID(receipt["id"]), UUID(receipt["parent_id"])
    with recovery.snapshot(env.engine) as reference:
        trusted = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            owned = (
                ConfigurationRetentionApproval.tenant_id == tenant,
                ConfigurationRetentionApproval.id == identifier,
            )
            if damage == "changed_receipt":
                session.execute(
                    update(ConfigurationRetentionApproval)
                    .where(*owned)
                    .values(published_version=999)
                )
            elif damage == "missing_receipt":
                session.execute(delete(ConfigurationRetentionApproval).where(*owned))
            elif damage == "changed_policy":
                policy = session.get(RetentionPolicyRevision, (tenant, receipt["policy_version"]))
                assert policy is not None
                policy.rationale = "Changed synthetic approval policy rationale"
            elif damage == "changed_successor":
                successor = session.scalar(
                    select(BaselineRevision).where(
                        BaselineRevision.tenant_id == tenant,
                        BaselineRevision.baseline_id == parent_id,
                        BaselineRevision.version == receipt["published_version"],
                    )
                )
                assert successor is not None
                successor.effective_from += timedelta(seconds=1)
            elif damage == "changed_peer":
                peer = session.scalar(
                    select(BaselinePeer).where(
                        BaselinePeer.tenant_id == tenant, BaselinePeer.revision_id == revision
                    )
                )
                assert peer is not None
                peer.label = "Changed retained peer label"
            elif kind == "baseline":
                baseline = session.get(BaselineRevision, revision)
                assert baseline is not None
                baseline.rationale = "Changed original synthetic baseline rationale"
            else:
                mapping = session.get(MappingRevision, revision)
                assert mapping is not None
                mapping.address = ip_address("192.0.2.92")
        with recovery.snapshot(env.engine) as candidate:
            reason = (
                "missing_configuration_approval"
                if damage == "missing_receipt"
                else "configuration_approval_mismatch"
            )
            for check in (
                lambda: recovery.check_coverage(reference, candidate),
                lambda: recovery.check_record(trusted, candidate),
            ):
                with pytest.raises(RecoveryBlocked, match=f"^{reason}$"):
                    check()
