"""Exercise administrator-confirmed configuration erasure through the real API."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import CONFIGURATION_ERASURE_ACTION, verify_chain
from mediguard_api.baselines.models import BaselinePeer, BaselineRevision, BaselineService
from mediguard_api.db import transaction
from mediguard_api.inventory.models import MappingRevision
from mediguard_api.retention.models import ConfigurationErasure
from mediguard_api.retention.recovery import capture_record, snapshot
from mediguard_api.retention.recovery_record import RecoveryBlocked
from sqlalchemy import select, text, update

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_configuration_erasure_plan import approved_revision
from tests.integration.test_configuration_erasure_storage import finite_approval
from tests.integration.test_configuration_retention_approval import RECEIPTS
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres
ERASURES = "/api/v1/retention-configuration-erasures"


def consent(plan):
    return {
        "operation_id": str(uuid4()),
        "confirm_erasure": True,
        "plan_sha256": plan["plan_sha256"],
    }


def audit_count(env):
    with transaction(env.engine) as session:
        return len(
            session.scalars(
                select(AuditEvent.id).where(
                    AuditEvent.tenant_id == env.scope.tenant_id,
                    AuditEvent.action == CONFIGURATION_ERASURE_ACTION,
                )
            ).all()
        )


@pytest.mark.parametrize("kind", ["baseline", "mapping"])
def test_erasure_commits_one_verified_receipt_and_recovers_exact_retry(sensor_env, kind):
    env, path, revision, headers, approved, target = approved_revision(
        sensor_env, kind, with_services=True
    )
    plan = fetch(env.client, target)
    request = consent(plan)
    response = env.client.post(target, headers=headers, json=request)
    assert response.status_code == 200, response.text
    receipt = response.json()
    assert receipt["id"] == request["operation_id"]
    assert receipt["approval_id"] == approved["id"]
    assert receipt["revision_id"] == str(revision) and receipt["revision_version"] == 1
    assert receipt["plan_sha256"] == plan["plan_sha256"]
    assert receipt["actor_id"] == str(env.ids["admin"])
    assert receipt["removed_peer_rows"] == receipt["removed_service_rows"] == (kind == "baseline")
    receipt_path = f"{ERASURES}/{receipt['id']}"
    assert fetch(env.client, receipt_path) == receipt
    env.clock.now += timedelta(seconds=15)
    assert env.client.post(target, headers=headers, json=request).json() == receipt
    assert fetch(env.client, target.removesuffix("/erasure")) == approved
    assert env.client.get(path).status_code == 410
    assert env.client.get(target).status_code == 410
    assert env.client.post(target, headers=headers, json=consent(plan)).status_code == 410
    conflicting = env.client.post(
        target, headers=headers, json={**request, "plan_sha256": "a" * 64}
    )
    assert (
        conflicting.status_code == 409
        and conflicting.json()["error"]["code"] == "operation_conflict"
    )

    with transaction(env.engine) as session:
        model = BaselineRevision if kind == "baseline" else MappingRevision
        old = session.scalar(
            select(model).where(model.tenant_id == env.scope.tenant_id, model.id == revision)
        )
        assert old.erasure_id == UUID(receipt["id"]) and old.rationale is None
        assert old.version == 1
        if kind == "baseline":
            assert old.peer_count == old.service_count == 0 and old.connection_byte_limit is None
            for leaf in (BaselineService, BaselinePeer):
                assert (
                    session.scalar(
                        select(leaf.id).where(
                            leaf.tenant_id == env.scope.tenant_id, leaf.revision_id == revision
                        )
                    )
                    is None
                )
            successor = session.scalar(
                select(BaselineRevision).where(
                    BaselineRevision.tenant_id == env.scope.tenant_id,
                    BaselineRevision.baseline_id == UUID(approved["parent_id"]),
                    BaselineRevision.version == 2,
                )
            )
            assert successor.connection_byte_limit == 4096 and successor.erasure_id is None
        else:
            assert old.address is None and old.identity_confidence is None
        assert verify_chain(session, env.scope).valid
    assert audit_count(env) == 1
    with snapshot(env.engine) as current:
        with pytest.raises(RecoveryBlocked, match="configuration_erasure_record_required"):
            capture_record(current)


def test_open_erasure_requires_current_admin_csrf_scope_and_explicit_consent(
    sensor_env, monkeypatch
):
    env, _, _, headers, _, target = approved_revision(sensor_env, "mapping")
    preview = fetch(env.client, target)
    valid = consent(preview)
    for body, status in (
        ({**valid, "confirm_erasure": False}, 422),
        ({**valid, "confirm_erasure": 1}, 422),
        ({**valid, "tenant_id": str(env.scope.tenant_id)}, 422),
        ({**valid, "plan_sha256": "a" * 64}, 409),
    ):
        assert env.client.post(target, headers=headers, json=body).status_code == status
    assert env.client.post(target, json=valid).status_code == 403
    with monkeypatch.context() as changed:
        runtime = env.app.state.auth
        changed.setattr(
            runtime, "settings", runtime.settings.model_copy(update={"app_env": "demo"})
        )
        refused = env.client.post(target, headers=headers, json=valid)
        assert refused.status_code == 403
        assert refused.json()["error"]["code"] == "configuration_erasure_disabled"
    assert audit_count(env) == 0
    assert fetch(env.client, target) == preview
    receipt_path = f"{ERASURES}/{valid['operation_id']}"
    for actor, tenant, expected in (("viewer", "lab-a", 403), ("foreign", "lab-b", 404)):
        foreign = mutation_headers(signin(env, actor, tenant=tenant))
        assert env.client.post(target, headers=foreign, json=valid).status_code == expected
        assert env.client.get(receipt_path).status_code == expected
    headers = mutation_headers(signin(env))
    assert env.client.post(target, headers=headers, json=valid).status_code == 200
    for actor, tenant, expected in (("viewer", "lab-a", 403), ("foreign", "lab-b", 404)):
        foreign = mutation_headers(signin(env, actor, tenant=tenant))
        assert env.client.get(receipt_path).status_code == expected
        assert env.client.post(target, headers=foreign, json=valid).status_code == expected


def test_configuration_erasure_commit_failure_rolls_back_header_leaves_and_audit(sensor_env):
    env, _, revision, headers, _, target = approved_revision(
        sensor_env, "baseline", with_services=True
    )
    preview = fetch(env.client, target)
    request = consent(preview)
    target_receipt = f"{ERASURES}/{request['operation_id']}"
    with env.engine.begin() as connection:
        connection.execute(
            text("CREATE TABLE erasure_guard (tenant_id uuid, id uuid, PRIMARY KEY (tenant_id,id))")
        )
        connection.execute(
            text(
                "ALTER TABLE retention_configuration_erasures ADD CONSTRAINT test_erasure_guard "
                "FOREIGN KEY (tenant_id, id) REFERENCES erasure_guard (tenant_id, id) "
                "DEFERRABLE INITIALLY DEFERRED"
            )
        )
    refused = env.client.post(target, headers=headers, json=request)
    assert refused.status_code == 409, refused.text
    assert env.client.get(target_receipt).status_code == 404
    assert fetch(env.client, target) == preview
    assert audit_count(env) == 0
    with transaction(env.engine) as session:
        assert session.get(BaselineRevision, revision).erasure_id is None
        for leaf in (BaselineService, BaselinePeer):
            assert (
                session.scalar(
                    select(leaf.id).where(
                        leaf.tenant_id == env.scope.tenant_id, leaf.revision_id == revision
                    )
                )
                is not None
            )
        session.execute(
            text("INSERT INTO erasure_guard(tenant_id,id) VALUES (:tenant,:operation)"),
            {"tenant": env.scope.tenant_id, "operation": UUID(request["operation_id"])},
        )
    committed = env.client.post(target, headers=headers, json=request)
    assert committed.status_code == 200, committed.text
    assert fetch(env.client, target_receipt) == committed.json()
    assert audit_count(env) == 1


def test_competing_erasure_intents_serialize_on_the_same_approved_revision(sensor_env):
    env, _, _, _, _, target = approved_revision(sensor_env, "mapping")
    preview = fetch(env.client, target)
    with TestClient(env.app) as first, TestClient(env.app) as second, ThreadPoolExecutor(2) as pool:
        checked_clients = [
            (client, mutation_headers(signin(env, client=client))) for client in (first, second)
        ]
        futures = [
            pool.submit(
                client.post,
                target,
                headers=headers,
                json=consent(preview),
            )
            for client, headers in checked_clients
        ]
        responses = [item.result(timeout=15) for item in futures]
    assert sorted(item.status_code for item in responses) == [200, 410]
    assert audit_count(env) == 1


@pytest.mark.parametrize("new_source_first", [True, False])
def test_erasure_and_source_admission_preserve_the_original_selection_window(
    sensor_env, monkeypatch, new_source_first
):
    env, approval, _, _, _, _, _ = finite_approval(sensor_env, "mapping", monkeypatch)
    target = f"{RECEIPTS}/{approval['id']}/erasure"
    request = consent(fetch(env.client, target))
    headers = mutation_headers(signin(env))
    if new_source_first:
        assert register(sensor_env).status_code == 200
        refused = env.client.post(target, headers=headers, json=request)
        assert refused.status_code == 409
        assert refused.json()["error"]["code"] == "configuration_erasure_review_changed"
        assert audit_count(env) == 0
    else:
        erased = env.client.post(target, headers=headers, json=request)
        assert erased.status_code == 200
        assert erased.json()["selection_window"] is not None
        refused = register(sensor_env)
        assert refused.status_code == 410
        assert refused.json()["error"]["code"] == "source_configuration_erased"
        assert audit_count(env) == 1


@pytest.mark.parametrize("damage", ["retained_header", "commitment"])
def test_erasure_receipt_refuses_changed_retained_facts(sensor_env, damage):
    env, _, revision, headers, _, target = approved_revision(sensor_env, "mapping")
    response = env.client.post(target, headers=headers, json=consent(fetch(env.client, target)))
    assert response.status_code == 200
    operation = response.json()["id"]
    with transaction(env.engine) as session:
        if damage == "retained_header":
            session.execute(
                update(MappingRevision)
                .where(
                    MappingRevision.tenant_id == env.scope.tenant_id, MappingRevision.id == revision
                )
                .values(state="retired")
            )
        else:
            session.execute(
                update(ConfigurationErasure)
                .where(
                    ConfigurationErasure.tenant_id == env.scope.tenant_id,
                    ConfigurationErasure.id == UUID(operation),
                )
                .values(publication_sha256="b" * 64)
            )
    refused = env.client.get(f"{ERASURES}/{operation}")
    assert refused.status_code == 503
    assert refused.json()["error"]["code"] == "configuration_erasure_unavailable"


def test_committed_erasure_receipt_survives_a_lost_write_response(sensor_env):
    env, _, _, _, _, target = approved_revision(sensor_env, "mapping")
    request = consent(fetch(env.client, target))

    async def disconnect(scope, receive, send_message):
        async def transport(message):
            if (
                scope.get("method") == "POST"
                and scope.get("path") == target
                and message["type"] == "http.response.start"
                and message["status"] == 200
            ):
                raise ConnectionResetError("synthetic erasure response lost")
            await send_message(message)

        await env.app(scope, receive, transport)

    with TestClient(disconnect, raise_server_exceptions=False) as client:
        headers = mutation_headers(signin(env, client=client))
        lost = client.post(target, headers=headers, json=request)
    assert lost.status_code == 500
    path = f"{ERASURES}/{request['operation_id']}"
    saved = fetch(env.client, path)
    assert saved["plan_sha256"] == request["plan_sha256"]
    assert audit_count(env) == 1
