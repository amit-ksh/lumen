"""Restore exact configuration erasure commitments through both recovery verifiers."""

from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from mediguard_api.audit.service import (
    CONFIGURATION_ERASURE_ACTION,
    CONFIGURATION_ERASURE_RESOURCE,
    AuditActor,
    AuditMetadata,
    append_audit,
)
from mediguard_api.baselines.models import BaselinePeer, BaselineRevision
from mediguard_api.db import transaction
from mediguard_api.inventory.models import MappingRevision
from mediguard_api.retention.models import ConfigurationErasure, RetentionPolicyRevision
from mediguard_api.retention.recovery import capture_record, check_coverage, check_record, snapshot
from mediguard_api.retention.recovery_record import RecoveryBlocked, RecoveryRecord, read_record
from mediguard_api.sources.models import SourceSession
from sqlalchemy import insert, update

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_configuration_erasure_plan import approved_revision
from tests.integration.test_configuration_erasure_storage import finite_approval
from tests.integration.test_configuration_erasure_transaction import consent
from tests.integration.test_configuration_retention_approval import RECEIPTS, intent
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_retention_api import POLICY
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("kind", ["baseline", "mapping"])
def test_portable_erasure_recovery_preserves_the_exact_approval_and_original_header(
    sensor_env, kind
):
    env, _, _, headers, _, target = approved_revision(sensor_env, kind, with_services=True)
    with snapshot(env.engine) as original:
        pre_erasure = capture_record(original)
        assert pre_erasure.version == 12
        assert check_record(pre_erasure, original).configuration_approval_count == 1
        response = env.client.post(target, headers=headers, json=consent(fetch(env.client, target)))
        assert response.status_code == 200, response.text
        with snapshot(env.engine) as current:
            captured = capture_record(current)
            assert captured.version == 13
            assert sorted(entry.configuration_erasure_count for entry in captured.tenants) == [0, 1]
            content = captured.canonical_bytes()
            verified = read_record(content, sha256(content).hexdigest())
            assert response.json()["id"].encode() not in content
            assert check_record(verified, current).configuration_erasure_count == 1
            assert check_coverage(current, current).configuration_erasure_count == 1
            for check in (
                lambda: check_record(verified, original),
                lambda: check_coverage(current, original),
            ):
                with pytest.raises(RecoveryBlocked, match="^missing_configuration_erasure$"):
                    check()
            incomplete = RecoveryRecord(
                version=12,
                tenants=tuple(
                    entry.model_copy(
                        update={
                            "configuration_erasure_count": None,
                            "configuration_erasure_sha256": None,
                        }
                    )
                    for entry in verified.tenants
                ),
            )
            with pytest.raises(RecoveryBlocked, match="^configuration_erasure_record_required$"):
                check_record(incomplete, current)


@pytest.mark.parametrize(
    ("damage", "reason"),
    [
        ("header", "configuration_erasure_mismatch"),
        ("original_digest", "configuration_erasure_mismatch"),
        ("restored_peer", "configuration_erasure_mismatch"),
        ("successor", "configuration_approval_mismatch"),
        ("policy", "configuration_approval_mismatch"),
    ],
)
def test_trusted_record_rejects_different_erased_configuration_under_the_same_audit(
    sensor_env, damage, reason
):
    kind = "mapping" if damage == "header" else "baseline"
    env, _, revision_id, headers, approval, target = approved_revision(sensor_env, kind)
    response = env.client.post(target, headers=headers, json=consent(fetch(env.client, target)))
    assert response.status_code == 200
    with snapshot(env.engine) as original:
        trusted = capture_record(original)
        tenant = env.scope.tenant_id
        with transaction(env.engine) as session:
            if damage == "header":
                session.execute(
                    update(MappingRevision)
                    .where(MappingRevision.tenant_id == tenant, MappingRevision.id == revision_id)
                    .values(state="retired")
                )
            elif damage == "original_digest":
                session.execute(
                    update(ConfigurationErasure)
                    .where(
                        ConfigurationErasure.tenant_id == tenant,
                        ConfigurationErasure.id == UUID(response.json()["id"]),
                    )
                    .values(publication_sha256="d" * 64)
                )
            elif damage == "restored_peer":
                session.execute(
                    insert(BaselinePeer).values(
                        tenant_id=tenant, revision_id=revision_id, address="192.0.2.42"
                    )
                )
            elif damage == "successor":
                session.execute(
                    update(BaselineRevision)
                    .where(
                        BaselineRevision.tenant_id == tenant,
                        BaselineRevision.baseline_id == UUID(approval["parent_id"]),
                        BaselineRevision.version == approval["published_version"],
                    )
                    .values(
                        effective_from=BaselineRevision.effective_from + timedelta(microseconds=1)
                    )
                )
            else:
                session.execute(
                    update(RetentionPolicyRevision)
                    .where(
                        RetentionPolicyRevision.tenant_id == tenant,
                        RetentionPolicyRevision.version == approval["policy_version"],
                    )
                    .values(rationale="Different fictional policy rationale after restore")
                )
        with snapshot(env.engine) as candidate:
            for check in (
                lambda: check_record(trusted, candidate),
                lambda: check_coverage(original, candidate),
            ):
                with pytest.raises(RecoveryBlocked, match=f"^{reason}$"):
                    check()


def test_erasure_recovery_rejects_a_restored_active_source_in_the_protected_window(
    sensor_env, monkeypatch
):
    env, approval, _, _, _, fixture, until = finite_approval(sensor_env, "mapping", monkeypatch)
    target = f"{RECEIPTS}/{approval['id']}/erasure"
    headers = mutation_headers(signin(env))
    assert (
        env.client.post(
            target, headers=headers, json=consent(fetch(env.client, target))
        ).status_code
        == 200
    )
    with monkeypatch.context() as changed:
        boundary = fixture.model_copy(
            update={"synthetic_start_at": until, "synthetic_end_at": until}
        )
        changed.setattr("mediguard_api.sources.service.approved_fixtures", lambda: (boundary,))
        registered = register(sensor_env)
    assert registered.status_code == 200
    source_id = UUID(registered.json()["source"]["id"])
    with snapshot(env.engine) as original:
        trusted = capture_record(original)
        with transaction(env.engine) as session:
            session.execute(
                update(SourceSession)
                .where(
                    SourceSession.tenant_id == env.scope.tenant_id, SourceSession.id == source_id
                )
                .values(
                    synthetic_start_at=fixture.synthetic_start_at,
                    synthetic_end_at=fixture.synthetic_end_at,
                )
            )
        with snapshot(env.engine) as candidate:
            with pytest.raises(RecoveryBlocked, match="^configuration_erasure_mismatch$"):
                check_record(trusted, candidate)
            with pytest.raises(RecoveryBlocked, match="^configuration_erasure_mismatch$"):
                check_coverage(original, candidate)


def test_erasure_recovery_preserves_multiple_verified_approvals_for_the_same_revision(sensor_env):
    env, revision, _, headers, _, _ = approved_revision(sensor_env, "mapping")
    policy = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 1,
            "expired_session_days": 7,
            "rationale": "Review a new isolated policy revision",
        },
    )
    assert policy.status_code == 200
    present = env.client.post(
        revision + "/approval", headers=headers, json=intent(fetch(env.client, revision)["timing"])
    )
    assert present.status_code == 200
    target = f"{RECEIPTS}/{present.json()['id']}/erasure"
    assert (
        env.client.post(
            target, headers=headers, json=consent(fetch(env.client, target))
        ).status_code
        == 200
    )
    with snapshot(env.engine) as current:
        captured = capture_record(current)
        assert captured.version == 13
        portable = check_record(captured, current)
        direct = check_coverage(current, current)
        assert portable == direct
        assert (
            portable.configuration_approval_count == 2 and portable.configuration_erasure_count == 1
        )


def test_recovery_refuses_an_erasure_audit_without_its_receipt(sensor_env):
    env, _, _, _, _, _ = approved_revision(sensor_env, "mapping")
    with transaction(env.engine) as session:
        append_audit(
            session,
            env.scope,
            actor=AuditActor(actor_type="user", user_id=env.ids["admin"]),
            action=CONFIGURATION_ERASURE_ACTION,
            resource_type=CONFIGURATION_ERASURE_RESOURCE,
            resource_id=uuid4(),
            request_id=uuid4(),
            metadata=AuditMetadata(
                reason_code="retention_approved", configuration_erasure_sha256="a" * 64
            ),
        )
    with snapshot(env.engine) as current:
        with pytest.raises(RecoveryBlocked, match="^missing_configuration_erasure$"):
            capture_record(current)
