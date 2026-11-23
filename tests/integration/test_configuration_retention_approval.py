"""Exercise durable configuration approvals through the ordinary administrator API."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from uuid import UUID, uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.inventory.models import MappingRevision
from mediguard_api.inventory.schemas import MappingCreate, MappingPublish
from mediguard_api.inventory.service import create_mapping, publish_mapping
from mediguard_api.retention.models import ConfigurationRetentionApproval
from mediguard_api.retention.recovery import capture_record, check_coverage, check_record, snapshot
from mediguard_api.retention.recovery_record import RecoveryBlocked
from mediguard_contracts.fixture_catalog import approved_fixtures
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_configuration_retention_review import PATH
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_retention_api import POLICY

pytestmark = pytest.mark.postgres
RECEIPTS = "/api/v1/retention-configuration-approvals"
ACTION = "retention.configuration_revision_approved"
RESOURCE = "configuration_retention_approval"


def publish_shadowed_revision(env, device, segment, kind, *, with_services=False):
    # A shadowed publication has no source-time interval for a fixture to select.
    now = env.clock()
    with transaction(env.engine) as session:
        if kind == "baseline":
            original = publish_baseline(
                session,
                env.scope,
                env.ids["admin"],
                device,
                segment,
                BaselinePublish(
                    expected_version=0,
                    peers=[{"address": "192.0.2.33", "label": "Fictional approved peer"}],
                    services=(
                        [{"peer_address": "192.0.2.33", "transport": "tcp", "port": 443}]
                        if with_services
                        else []
                    ),
                    connection_byte_limit="4096" if with_services else None,
                    rationale="Reviewed obsolete synthetic baseline",
                ),
                now,
                uuid4(),
            )
            publish_baseline(
                session,
                env.scope,
                env.ids["admin"],
                device,
                segment,
                BaselinePublish(
                    expected_version=1,
                    peers=[],
                    services=[],
                    rationale="Replace the synthetic baseline at the same instant",
                ),
                now,
                uuid4(),
            )
            return original.id

        mapping = create_mapping(
            session,
            env.scope,
            env.ids["admin"],
            MappingCreate(
                device_id=device,
                capture_segment_id=segment,
                address="192.0.2.91",
                identity_confidence="high",
                rationale="Reviewed obsolete synthetic mapping",
            ),
            now,
            uuid4(),
        )
        original = session.scalar(
            select(MappingRevision).where(
                MappingRevision.tenant_id == env.scope.tenant_id,
                MappingRevision.mapping_id == mapping.id,
                MappingRevision.version == 1,
            )
        )
        assert original is not None
        publish_mapping(
            session,
            env.scope,
            env.ids["admin"],
            mapping.id,
            MappingPublish(
                version=1,
                address="192.0.2.91",
                identity_confidence="high",
                state="retired",
                rationale="Replace the synthetic mapping at the same instant",
            ),
            now,
            uuid4(),
        )
        return original.id


def create_shadowed_revision(sensor_env, kind, *, with_services=False):
    env = sensor_env.auth
    start = min(item.synthetic_start_at for item in approved_fixtures())
    devices, _ = configuration(
        sensor_env, {"synthetic_start_at": start.isoformat()}, baseline="missing"
    )
    revision = publish_shadowed_revision(
        env, devices[0], UUID(sensor_env.segment["id"]), kind, with_services=with_services
    )
    headers = mutation_headers(signin(env))
    response = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 0,
            "configuration_revision_days": 1,
            "rationale": "Review superseded synthetic publications",
        },
    )
    assert response.status_code == 200, response.text
    path = f"{PATH}/{kind}/{revision}"
    timing = fetch(env.client, path)["timing"]
    assert timing["status"] == "age_not_reached"
    return env, path, revision, timing, headers


def intent(timing):
    return {
        "confirm_approval": True,
        "operation_id": str(uuid4()),
        "policy_version": timing["policy_version"],
        "review_sha256": timing["review_sha256"],
    }


@pytest.mark.parametrize("kind", ["baseline", "mapping"])
def test_configuration_approval_binds_ownership_clock_policy_audit_and_retry(sensor_env, kind):
    env, path, revision, timing, headers = create_shadowed_revision(sensor_env, kind)
    consent = intent(timing)
    target = path + "/approval"
    assert env.client.post(target, headers=headers, json=consent).status_code == 409
    env.clock.now = datetime.fromisoformat(timing["review_after"])
    headers = mutation_headers(signin(env))
    for change, status in (
        ({"confirm_approval": 1}, 422),
        ({"tenant_id": str(env.scope.tenant_id)}, 422),
        ({"approved_at": timing["review_after"]}, 422),
        ({"policy_version": 2}, 409),
        ({"review_sha256": "a" * 64}, 409),
    ):
        assert (
            env.client.post(target, headers=headers, json={**consent, **change}).status_code
            == status
        )
    assert env.client.post(target, json=consent).status_code == 403
    approved = env.client.post(target, headers=headers, json=consent)
    assert approved.status_code == 200, approved.text
    receipt = approved.json()
    assert receipt["id"] == consent["operation_id"]
    assert receipt["tenant_id"] == str(env.scope.tenant_id)
    assert receipt["kind"] == kind and receipt["revision_id"] == str(revision)
    assert receipt["approved_by"] == str(env.ids["admin"])
    assert receipt["approved_at"] == timing["review_after"]
    assert receipt["review_sha256"] == timing["review_sha256"]

    receipt_path = f"{RECEIPTS}/{receipt['id']}"
    assert fetch(env.client, receipt_path) == receipt
    discovery = fetch(env.client, path)
    assert discovery["matching_approval_id"] == discovery["latest_approval_id"] == receipt["id"]
    assert env.client.post(target, headers=headers, json=consent).json() == receipt
    assert env.client.post(target, headers=headers, json=intent(timing)).status_code == 409
    foreign_headers = mutation_headers(signin(env, "foreign", tenant="lab-b"))
    assert env.client.get(receipt_path).status_code == 404
    assert env.client.post(target, headers=foreign_headers, json=consent).status_code == 404
    viewer_headers = mutation_headers(signin(env, "viewer"))
    assert env.client.get(receipt_path).status_code == 403
    assert env.client.post(target, headers=viewer_headers, json=consent).status_code == 403

    headers = mutation_headers(signin(env))
    disabled = env.client.patch(
        POLICY,
        headers=headers,
        json={
            "version": 1,
            "configuration_revision_days": None,
            "rationale": "Pause configuration retention in the synthetic lab",
        },
    )
    assert disabled.status_code == 200, disabled.text
    assert env.client.post(target, headers=headers, json=consent).json() == receipt
    historical = fetch(env.client, path)
    assert historical["timing"]["status"] == "policy_disabled"
    assert historical["matching_approval_id"] is None
    assert historical["latest_approval_id"] == receipt["id"]
    with transaction(env.engine) as session:
        rows = session.scalars(
            select(AuditEvent).where(
                AuditEvent.tenant_id == env.scope.tenant_id,
                AuditEvent.action == ACTION,
            )
        ).all()
        assert len(rows) == 1 and rows[0].resource_id == UUID(receipt["id"])
        assert rows[0].resource_type == RESOURCE
        assert rows[0].details.keys() == {
            "outcome",
            "reason_code",
            "fields_changed",
            "configuration_approval_sha256",
        }
        assert verify_chain(session, env.scope).valid


def test_approval_commit_failure_rolls_back_the_audit_and_allows_exact_retry(sensor_env):
    env, path, _, timing, _ = create_shadowed_revision(sensor_env, "baseline")
    env.clock.now = datetime.fromisoformat(timing["review_after"])
    consent = intent(timing)
    with transaction(env.engine) as session:
        session.execute(
            text(
                "ALTER TABLE retention_configuration_approvals "
                "ADD CONSTRAINT synthetic_commit_failure "
                "FOREIGN KEY (tenant_id, parent_id) REFERENCES retention_configuration_approvals "
                "(tenant_id, id) DEFERRABLE INITIALLY DEFERRED"
            )
        )
    with TestClient(env.app, raise_server_exceptions=False) as client:
        headers = mutation_headers(signin(env, client=client))
        response = client.post(path + "/approval", headers=headers, json=consent)
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "resource_conflict"
        receipt_url = f"{RECEIPTS}/{consent['operation_id']}"
        assert client.get(receipt_url).status_code == 404
        with transaction(env.engine) as session:
            assert (
                session.scalar(
                    select(AuditEvent.id).where(
                        AuditEvent.tenant_id == env.scope.tenant_id,
                        AuditEvent.action == ACTION,
                    )
                )
                is None
            )
            assert verify_chain(session, env.scope).valid
            session.execute(
                text(
                    "ALTER TABLE retention_configuration_approvals "
                    "DROP CONSTRAINT synthetic_commit_failure"
                )
            )
        retry = client.post(path + "/approval", headers=headers, json=consent)
        assert retry.status_code == 200
        assert fetch(client, receipt_url) == retry.json()


def test_competing_approvals_record_once_and_a_new_review_can_be_approved(sensor_env):
    env, path, _, timing, _ = create_shadowed_revision(sensor_env, "mapping")
    env.clock.now = datetime.fromisoformat(timing["review_after"])
    with TestClient(env.app) as first, TestClient(env.app) as second:
        first_headers = mutation_headers(signin(env, client=first))
        second_headers = mutation_headers(signin(env, client=second))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [
                pool.submit(client.post, path + "/approval", headers=headers, json=intent(timing))
                for client, headers in ((first, first_headers), (second, second_headers))
            ]
            responses = [item.result(timeout=15) for item in results]
        assert sorted(response.status_code for response in responses) == [200, 409]
        prior = next(response.json() for response in responses if response.status_code == 200)
        conflict = next(response.json() for response in responses if response.status_code == 409)
        assert conflict["error"]["code"] == "review_already_approved"
        changed = first.patch(
            POLICY,
            headers=first_headers,
            json={
                "version": 1,
                "expired_session_days": 11,
                "rationale": "Change a separate synthetic period",
            },
        )
        assert changed.status_code == 200
        renewed = fetch(first, path)["timing"]
        assert renewed["review_sha256"] != timing["review_sha256"]
        fresh = first.post(path + "/approval", headers=first_headers, json=intent(renewed))
        assert fresh.status_code == 200
        assert fresh.json()["id"] != prior["id"]
        discovery = fetch(first, path)
        assert (
            discovery["matching_approval_id"]
            == discovery["latest_approval_id"]
            == fresh.json()["id"]
        )
        assert fetch(first, f"{RECEIPTS}/{prior['id']}") == prior
        with snapshot(env.engine) as current:
            captured = capture_record(current)
            assert check_record(captured, current).configuration_approval_count == 2


def test_downgrade_and_recovery_refuse_uncovered_or_damaged_approval_history(sensor_env):
    env, path, _, timing, _ = create_shadowed_revision(sensor_env, "baseline")
    env.clock.now = datetime.fromisoformat(timing["review_after"])
    headers = mutation_headers(signin(env))
    with snapshot(env.engine) as prior:
        old_record = capture_record(prior)
    response = env.client.post(path + "/approval", headers=headers, json=intent(timing))
    assert response.status_code == 200
    result = response.json()
    key = UUID(result["id"])
    receipt_path = f"{RECEIPTS}/{key}"
    approval = ConfigurationRetentionApproval
    owned = (approval.tenant_id == env.scope.tenant_id, approval.id == key)
    with pytest.raises(IntegrityError) as constraint, transaction(env.engine) as session:
        session.execute(update(approval).where(*owned).values(parent_id=uuid4()))
    assert constraint.value.orig.diag.constraint_name == "fk_config_approval_baseline_revision"

    for audit_only in (False, True):
        with env.engine.begin() as connection:
            assert (
                connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
            )
        with pytest.raises(RuntimeError, match="Configuration approval history"):
            with env.engine.begin() as connection:
                command.downgrade(migration_config(connection), "0038_configuration_retention")
        with snapshot(env.engine) as current:
            with pytest.raises(RecoveryBlocked, match="configuration_approval_record_required"):
                check_record(old_record, current)
            if audit_only:
                with pytest.raises(RecoveryBlocked, match="^missing_configuration_approval$"):
                    capture_record(current)
                with pytest.raises(RecoveryBlocked, match="^missing_configuration_approval$"):
                    check_coverage(current, current)
            else:
                assert capture_record(current).version == 12
                assert check_coverage(current, current).configuration_approval_count == 1
        if audit_only:
            continue
        with transaction(env.engine) as session:
            session.execute(update(approval).where(*owned).values(published_version=999))
        assert env.client.get(receipt_path).status_code == 503
        with transaction(env.engine) as session:
            session.execute(delete(approval).where(*owned))
        assert env.client.get(receipt_path).status_code == 503
