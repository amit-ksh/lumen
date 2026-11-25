"""Verify exact, operator-confirmed device erasure against PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import DEVICE_ERASURE_ACTION, AuditActor, verify_chain
from mediguard_api.auth.models import Role
from mediguard_api.auth.service import provision_user
from mediguard_api.db import transaction
from mediguard_api.inventory.models import Device
from mediguard_api.retention import purge
from mediguard_api.retention.models import DeviceErasure
from sqlalchemy import select, text, update

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_identity_erasure_plan import (
    DEVICE_CLEAR,
    DEVICE_PRESERVE,
    _approve,
)
from tests.integration.test_identity_erasure_plan import (
    _route as target_for,
)
from tests.integration.test_identity_erasure_plan import (
    approved_inventory as approved_inventory,
)
from tests.integration.test_identity_retention_approval import RECEIPTS
from tests.integration.test_identity_retention_policy import DEVICE, SOURCE, patch_policy
from tests.integration.test_investigation_reads import fetch
from tests.integration.test_retention_api import RUNS
from tests.integration.test_retention_eligibility import mature_source as mature_source
from tests.integration.test_retention_source_guards import domain_snapshot, request_operation
from tests.integration.test_retention_storage import source_storage as source_storage

pytestmark = pytest.mark.postgres
ERASURES = "/api/v1/retention-device-erasures"


def consent(plan):
    return {
        "operation_id": str(uuid4()),
        "confirm_erasure": True,
        "plan_sha256": plan["plan_sha256"],
    }


def other_digest(value):
    return ("1" if value[0] == "0" else "0") + value[1:]


def erasure_audits(session, tenant):
    return session.scalars(
        select(AuditEvent).where(
            AuditEvent.tenant_id == tenant, AuditEvent.action == DEVICE_ERASURE_ACTION
        )
    ).all()


def test_device_erasure_commits_one_verified_receipt_and_recovers_exact_retry(approved_inventory):
    fixture, headers, approval = approved_inventory
    env = fixture.auth
    target = target_for(approval["id"])
    device = approval["identity_id"]
    device_path = f"/api/v1/devices/{device}"
    mapping_path = f"/api/v1/device-mappings/{fixture.mapping['id']}/revisions"
    original = fetch(env.client, device_path)
    mappings = fetch(env.client, mapping_path)
    preview = fetch(env.client, target)
    assert preview["execution_available"] is True
    request = consent(preview)
    receipt_path = f"{ERASURES}/{request['operation_id']}"
    assert env.client.get(receipt_path).status_code == 404

    result = env.client.post(target, headers=headers, json=request)
    assert result.status_code == 200, result.text
    saved = result.json()
    assert saved["id"] == request["operation_id"]
    assert saved["tenant_id"] == str(env.scope.tenant_id)
    assert saved["approval_id"] == approval["id"]
    assert saved["device_id"] == device
    assert saved["device_version"] == original["version"]
    assert saved["archived_at"] == original["archived_at"]
    assert saved["plan_sha256"] == request["plan_sha256"]
    assert saved["actor_id"] == str(env.ids["admin"])
    assert fetch(env.client, receipt_path) == saved

    env.clock.now += timedelta(seconds=15)
    assert env.client.post(target, headers=headers, json=request).json() == saved
    conflicting = env.client.post(
        target, headers=headers, json={**request, "plan_sha256": other_digest(saved["plan_sha256"])}
    )
    assert (
        conflicting.status_code == 409
        and conflicting.json()["error"]["code"] == "operation_conflict"
    )
    redirected = env.client.post(target_for(uuid4()), headers=headers, json=request)
    assert redirected.status_code == 409
    assert redirected.json()["error"]["code"] == "operation_conflict"
    another = env.client.post(target, headers=headers, json=consent(preview))
    assert another.status_code == 409
    assert another.json()["error"]["code"] == "identity_erasure_review_changed"
    assert fetch(env.client, f"{RECEIPTS}/{approval['id']}") == approval
    assert fetch(env.client, mapping_path) == mappings

    header = {key: original[key] for key in DEVICE_PRESERVE}
    assert fetch(env.client, device_path) == {
        **header,
        "state": "erased",
        "erasure_id": saved["id"],
    }
    for response in (result, env.client.get(receipt_path), env.client.get(device_path)):
        for key in DEVICE_CLEAR:
            assert key not in response.json()
    with transaction(env.engine) as session:
        row = session.get(Device, UUID(device))
        assert row is not None and row.tenant_id == env.scope.tenant_id
        assert all(getattr(row, key) is None for key in DEVICE_CLEAR)
        typed = session.get(DeviceErasure, (env.scope.tenant_id, UUID(saved["id"])))
        assert typed is not None and typed.device_id == row.id
        audits = erasure_audits(session, env.scope.tenant_id)
        assert len(audits) == 1
        assert audits[0].id == typed.audit_id and audits[0].resource_id == typed.id
        assert verify_chain(session, env.scope).valid


def test_device_erasure_requires_admin_csrf_ownership_and_explicit_confirmation(
    approved_inventory, monkeypatch
):
    fixture, headers, approval = approved_inventory
    env = fixture.auth
    target = target_for(approval["id"])
    preview = fetch(env.client, target)
    request = consent(preview)
    receipt_path = f"{ERASURES}/{request['operation_id']}"
    before = domain_snapshot(fixture)
    for extra in (
        {"confirm_erasure": False},
        {"confirm_erasure": 1},
        {"confirm_erasure": "true"},
        {"tenant_id": str(env.scope.tenant_id)},
    ):
        assert (
            env.client.post(target, headers=headers, json={**request, **extra}).status_code == 422
        )
    assert env.client.post(target, json=request).status_code == 403
    with monkeypatch.context() as changed:
        runtime = env.app.state.auth
        changed.setattr(
            runtime, "settings", runtime.settings.model_copy(update={"app_env": "demo"})
        )
        response = env.client.post(target, headers=headers, json=request)
        assert (
            response.status_code == 403
            and response.json()["error"]["code"] == "device_erasure_disabled"
        )
    assert env.client.get(receipt_path).status_code == 404
    assert fetch(env.client, target) == preview
    assert domain_snapshot(fixture) == before

    for actor, tenant, expected in (("viewer", "lab-a", 403), ("foreign", "lab-b", 404)):
        authority = mutation_headers(signin(env, actor, tenant=tenant))
        assert env.client.post(target, headers=authority, json=request).status_code == expected
        assert env.client.get(receipt_path).status_code == expected
    headers = mutation_headers(signin(env))
    completed = env.client.post(target, headers=headers, json=request)
    assert completed.status_code == 200
    with transaction(env.engine) as session:
        provision_user(
            session,
            env.scope,
            actor=AuditActor(actor_type="system"),
            user_id=uuid4(),
            username="other-admin",
            display_name="Fictional second administrator",
            password_hash=env.encoded,
            role=Role.ADMIN,
            request_id=uuid4(),
        )
    other_admin = mutation_headers(signin(env, "other-admin"))
    assert fetch(env.client, receipt_path) == completed.json()
    tried = env.client.post(target, headers=other_admin, json=request)
    assert tried.status_code == 409 and tried.json()["error"]["code"] == "operation_conflict"
    for actor, tenant, expected in (("analyst", "lab-a", 403), ("foreign", "lab-b", 404)):
        authority = mutation_headers(signin(env, actor, tenant=tenant))
        assert env.client.get(receipt_path).status_code == expected
        assert env.client.post(target, headers=authority, json=request).status_code == expected


@pytest.mark.parametrize("drift", ["digest", "policy", "device"])
def test_device_erasure_rejects_stale_or_substituted_preview(approved_inventory, drift):
    fixture, headers, approval = approved_inventory
    env = fixture.auth
    target = target_for(approval["id"])
    request = consent(fetch(env.client, target))
    if drift == "policy":
        assert patch_policy(env, headers, 1, **{DEVICE: None}).status_code == 200
    elif drift == "device":
        with transaction(env.engine) as session:
            session.execute(
                update(Device)
                .where(
                    Device.tenant_id == env.scope.tenant_id,
                    Device.id == UUID(approval["identity_id"]),
                )
                .values(description="Separate synthetic profile revision")
            )
    else:
        request["plan_sha256"] = other_digest(request["plan_sha256"])
    before = domain_snapshot(fixture)
    refused = env.client.post(target, headers=headers, json=request)
    assert refused.status_code == 409, refused.text
    assert refused.json()["error"]["code"] == "identity_erasure_review_changed"
    assert env.client.get(f"{ERASURES}/{request['operation_id']}").status_code == 404
    assert domain_snapshot(fixture) == before


def test_failed_device_erasure_commit_rolls_back_profile_audit_and_receipt(approved_inventory):
    fixture, headers, approval = approved_inventory
    env = fixture.auth
    target = target_for(approval["id"])
    preview = fetch(env.client, target)
    request = consent(preview)
    receipt_path = f"{ERASURES}/{request['operation_id']}"
    with env.engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE erasure_commit_guard (tenant_id uuid, id uuid, "
                "PRIMARY KEY (tenant_id,id))"
            )
        )
        connection.execute(
            text(
                "ALTER TABLE retention_device_erasures ADD CONSTRAINT test_device_erasure_guard "
                "FOREIGN KEY (tenant_id,id) REFERENCES erasure_commit_guard (tenant_id,id) "
                "DEFERRABLE INITIALLY DEFERRED"
            )
        )

    before = domain_snapshot(fixture)
    rejected = env.client.post(target, headers=headers, json=request)
    assert rejected.status_code == 409, rejected.text
    assert env.client.get(receipt_path).status_code == 404
    assert fetch(env.client, target) == preview
    assert domain_snapshot(fixture) == before
    with env.engine.begin() as connection:
        connection.execute(
            text("INSERT INTO erasure_commit_guard(tenant_id,id) VALUES (:tenant,:operation)"),
            {"tenant": env.scope.tenant_id, "operation": UUID(request["operation_id"])},
        )
    committed = env.client.post(target, headers=headers, json=request)
    assert committed.status_code == 200, committed.text
    assert fetch(env.client, receipt_path) == committed.json()


def test_competing_device_erasure_operations_commit_once(approved_inventory):
    fixture, _, approval = approved_inventory
    env = fixture.auth
    target = target_for(approval["id"])
    preview = fetch(env.client, target)
    with TestClient(env.app) as first, TestClient(env.app) as second, ThreadPoolExecutor(2) as pool:
        clients = [
            (client, mutation_headers(signin(env, client=client))) for client in (first, second)
        ]
        outcomes = [
            pool.submit(client.post, target, headers=headers, json=consent(preview))
            for client, headers in clients
        ]
        responses = [future.result(timeout=15) for future in outcomes]
    assert sorted(response.status_code for response in responses) == [200, 409]
    failure = next(response for response in responses if response.status_code == 409)
    assert failure.json()["error"]["code"] == "identity_erasure_review_changed"
    with transaction(env.engine) as session:
        assert len(erasure_audits(session, env.scope.tenant_id)) == 1


@pytest.mark.parametrize("damage", ["retained_clock", "device_commitment"])
def test_device_receipt_refuses_changed_retained_evidence(approved_inventory, damage):
    fixture, headers, approval = approved_inventory
    env = fixture.auth
    target = target_for(approval["id"])
    result = env.client.post(target, headers=headers, json=consent(fetch(env.client, target)))
    assert result.status_code == 200, result.text
    saved = result.json()
    with transaction(env.engine) as session:
        if damage == "retained_clock":
            row = session.get(Device, UUID(saved["device_id"]))
            assert row is not None and row.tenant_id == env.scope.tenant_id
            row.updated_at += timedelta(microseconds=1)
        else:
            erased = session.get(DeviceErasure, (env.scope.tenant_id, UUID(saved["id"])))
            assert erased is not None
            erased.device_sha256 = other_digest(erased.device_sha256)
    refused = env.client.get(f"{ERASURES}/{saved['id']}")
    assert refused.status_code == 503, refused.text


def test_device_erasure_receipt_survives_a_lost_write_response(approved_inventory):
    fixture, headers, approval = approved_inventory
    env = fixture.auth
    target = target_for(approval["id"])
    request = consent(fetch(env.client, target))

    async def disconnect(scope, receive, send):
        async def transport(message):
            if (
                scope.get("method") == "POST"
                and scope.get("path") == target
                and message["type"] == "http.response.start"
                and message["status"] == 200
            ):
                raise ConnectionResetError("synthetic device erasure response lost")
            await send(message)

        await env.app(scope, receive, transport)

    with TestClient(disconnect, raise_server_exceptions=False) as client:
        authority = mutation_headers(signin(env, client=client))
        lost = client.post(target, headers=authority, json=request)
    assert lost.status_code == 500
    saved = fetch(env.client, f"{ERASURES}/{request['operation_id']}")
    assert saved["approval_id"] == approval["id"] and saved["plan_sha256"] == request["plan_sha256"]
    assert env.client.post(target, headers=headers, json=request).json() == saved
    with transaction(env.engine) as session:
        assert len(erasure_audits(session, env.scope.tenant_id)) == 1


def test_source_identity_preview_cannot_be_executed_by_device_route(mature_source):
    fixture, source, completion = mature_source
    env = fixture.auth
    headers = mutation_headers(signin(env))
    assert patch_policy(env, headers, 1, **{SOURCE: 7}).status_code == 200
    operation = str(uuid4())
    started = env.client.post(
        RUNS,
        headers=headers,
        json={"operation_id": operation, "source_session_id": source["id"], "policy_version": 2},
    )
    assert started.status_code == 200
    for _ in purge.PHASES:
        assert purge.run_one(env.engine, env.scope, env.clock) == "progressed"
    assert fetch(env.client, f"{RUNS}/{operation}")["state"] == "done"
    approval = _approve(env, headers, "source", source["id"])
    target = target_for(approval["id"])
    preview = fetch(env.client, target)
    assert preview["execution_available"] is False
    before = domain_snapshot(fixture)
    request = consent(preview)
    result = env.client.post(target, headers=headers, json=request)
    assert (
        result.status_code == 409 and result.json()["error"]["code"] == "identity_erasure_read_only"
    )
    assert env.client.get(f"{ERASURES}/{request['operation_id']}").status_code == 404
    assert fetch(env.client, target) == preview
    assert request_operation(fixture, source, completion, "register").status_code == 410
    assert domain_snapshot(fixture) == before
