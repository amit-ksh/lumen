"""Exercise exact audit epoch approval and recovery in an owned PostgreSQL schema."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from mediguard_api.audit.epoch_dependencies import dependency_proof
from mediguard_api.audit.epoch_models import AuditEpochSeal
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import (
    AUDIT_EPOCH_SEAL_ACTION,
    AUDIT_EPOCH_SEAL_RESOURCE,
    AuditActor,
    AuditMetadata,
    append_audit,
    hash_entry,
)
from mediguard_api.auth.models import Role
from mediguard_api.auth.service import provision_user
from mediguard_api.db import transaction
from mediguard_api.investigations.models import InvestigationHistory
from mediguard_api.retention import recovery
from mediguard_api.retention.recovery_record import RecoveryBlocked, RecoveryRecord, read_record
from sqlalchemy import select, text, update

from tests.integration.auth_support import AuthEnvironment, mutation_headers, signin
from tests.integration.test_audit_api import append_event, resequence_clocks

PREVIEW = "/api/v1/audit/epoch-preview"
SEALS = "/api/v1/audit/epoch-seals"
pytestmark = pytest.mark.postgres


def age_owned_chain(env: AuthEnvironment) -> None:
    with transaction(env.engine) as session:
        head = session.get(AuditHead, env.scope.tenant_id)
        assert head is not None
        count = head.last_sequence
    resequence_clocks(env, [env.clock() - timedelta(days=2)] * count)


def get_preview(env: AuthEnvironment, *, execution_available: bool = True) -> dict:
    response = env.client.get(PREVIEW, params={"retention_days": 1})
    assert response.status_code == 200
    data = response.json()
    assert data["verification"]["status"] == "verified" and data["seal_plan_sha256"]
    assert data["seal_execution_available"] is execution_available
    return data


def consent(plan: dict) -> dict:
    return {
        "operation_id": str(uuid4()),
        "retention_days": 1,
        "plan_sha256": plan["seal_plan_sha256"],
        "confirm_seal": True,
    }


def test_exact_seal_survives_appends_and_requires_format_16(auth_env: AuthEnvironment) -> None:
    env = auth_env
    headers = mutation_headers(signin(env))
    age_owned_chain(env)
    stale_plan = get_preview(env)
    append_event(env, env.scope, "user.updated", "user")
    stale = env.client.post(SEALS, headers=headers, json=consent(stale_plan))
    assert stale.status_code == 409

    plan = get_preview(env)
    payload = consent(plan)
    path = f"{SEALS}/{payload['operation_id']}"
    with recovery.snapshot(env.engine) as before:
        legacy = recovery.capture_record(before)
        old_bytes = legacy.canonical_bytes()
        assert legacy.version < 16 and b"audit_epoch_seal" not in old_bytes

        result = env.client.post(SEALS, headers=headers, json=payload)
        assert result.status_code == 200
        receipt = result.json()
        assert receipt["id"] == payload["operation_id"]
        assert receipt["actor_id"] == str(env.ids["admin"])
        assert receipt["plan_sha256"] == plan["seal_plan_sha256"]
        assert receipt["through_hash"] == plan["prefix"]["through_hash"]
        assert receipt["head_hash"] == plan["verification"]["head_hash"]
        assert receipt["dependency_sha256"] == plan["prefix"]["dependency_sha256"]

        _, later_audit = append_event(env, env.scope, "user.updated", "user")
        assert str(later_audit) != receipt["audit_id"]
        env.clock.now += timedelta(seconds=61)
        sealed_preview = get_preview(env, execution_available=False)
        assert sealed_preview["prefix"] == plan["prefix"]
        assert env.client.get(path).json() == receipt
        assert env.client.post(SEALS, headers=headers, json=payload).json() == receipt
        alternate = {**payload, "plan_sha256": "f" * 64}
        assert env.client.post(SEALS, headers=headers, json=alternate).status_code == 409
        assert env.client.post(SEALS, headers=headers, json=consent(plan)).status_code == 409

        with recovery.snapshot(env.engine) as current, recovery.snapshot(env.engine) as restored:
            captured = recovery.capture_record(current)
            assert captured.version == 16
            assert sorted(entry.audit_epoch_seal_count for entry in captured.tenants) == [0, 1]
            encoded = captured.canonical_bytes()
            assert receipt["id"].encode() not in encoded
            assert receipt["plan_sha256"].encode() not in encoded
            trusted = read_record(encoded, sha256(encoded).hexdigest())
            assert recovery.check_record(trusted, restored).audit_epoch_seal_count == 1
            assert recovery.check_coverage(current, restored).audit_epoch_seal_count == 1
            with pytest.raises(RecoveryBlocked, match="^missing_audit_epoch_seal$"):
                recovery.check_record(trusted, before)
            with pytest.raises(RecoveryBlocked, match="^missing_audit_epoch_seal$"):
                recovery.check_coverage(current, before)
            downgraded = RecoveryRecord(
                version=15,
                tenants=tuple(
                    entry.model_copy(
                        update={"audit_epoch_seal_count": None, "audit_epoch_seal_sha256": None}
                    )
                    for entry in captured.tenants
                ),
            )
            with pytest.raises(RecoveryBlocked, match="^legacy_audit_epoch_seal_unsupported$"):
                recovery.check_record(downgraded, restored)
        assert recovery.capture_record(before).canonical_bytes() == old_bytes

    analyst = mutation_headers(signin(env, "analyst"))
    assert env.client.get(path).status_code == 403
    assert env.client.post(SEALS, headers=analyst, json=payload).status_code == 403
    signin(env, "foreign", tenant="lab-b")
    assert env.client.get(path).status_code == 404


def test_same_count_dependency_replacement_invalidates_seal(auth_env: AuthEnvironment) -> None:
    env = auth_env
    headers = mutation_headers(signin(env))
    created = env.client.post(
        "/api/v1/incidents",
        headers=headers,
        json={
            "operation_id": str(uuid4()),
            "title": "Synthetic seal dependency",
            "summary": "Human review of synthetic linked audit history.",
        },
    )
    assert created.status_code == 200
    incident = UUID(created.json()["incident_id"])
    age_owned_chain(env)
    plan = get_preview(env)
    payload = consent(plan)
    sealed = env.client.post(SEALS, headers=headers, json=payload)
    assert sealed.status_code == 200
    through = int(sealed.json()["through_sequence"])
    with recovery.snapshot(env.engine) as reference:
        captured = recovery.capture_record(reference)
        before_counts, before_digest = dependency_proof(
            reference, env.scope, through_sequence=through
        )
        assert before_counts["investigation_history"] == 1
        with transaction(env.engine) as session:
            result = session.execute(
                update(InvestigationHistory)
                .where(
                    InvestigationHistory.tenant_id == env.scope.tenant_id,
                    InvestigationHistory.incident_id == incident,
                )
                .values(id=uuid4())
            )
            assert result.rowcount == 1
        with recovery.snapshot(env.engine) as restored:
            counts, digest = dependency_proof(restored, env.scope, through_sequence=through)
            assert counts == before_counts and digest != before_digest
            with pytest.raises(RecoveryBlocked, match="^audit_epoch_seal_mismatch$"):
                recovery.capture_record(restored)
            with pytest.raises(RecoveryBlocked, match="^audit_epoch_seal_mismatch$"):
                recovery.check_record(captured, restored)
            with pytest.raises(RecoveryBlocked, match="^audit_epoch_seal_mismatch$"):
                recovery.check_coverage(reference, restored)
    assert env.client.get(f"{SEALS}/{payload['operation_id']}").status_code == 503


def test_seal_requires_csrf_confirmation_and_test_profile(
    auth_env: AuthEnvironment, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = auth_env
    headers = mutation_headers(signin(env))
    age_owned_chain(env)
    payload = consent(get_preview(env))
    assert env.client.post(SEALS, json=payload).status_code == 403
    assert (
        env.client.post(SEALS, headers=headers, json={**payload, "confirm_seal": False}).status_code
        == 422
    )
    runtime = env.app.state.auth
    with monkeypatch.context() as patch:
        patch.setattr(runtime, "settings", runtime.settings.model_copy(update={"app_env": "demo"}))
        disabled = get_preview(env, execution_available=False)
        assert disabled["seal_plan_sha256"] == payload["plan_sha256"]
        assert env.client.post(SEALS, headers=headers, json=payload).status_code == 403
    assert env.client.get(f"{SEALS}/{payload['operation_id']}").status_code == 404
    with recovery.snapshot(env.engine) as unchanged:
        assert recovery.capture_record(unchanged).version < 16


def test_orphaned_seal_audit_blocks_old_and_new_recovery_attempts(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    signin(env)
    age_owned_chain(env)
    with recovery.snapshot(env.engine) as before:
        legacy = recovery.capture_record(before)
    with transaction(env.engine) as session:
        append_audit(
            session,
            env.scope,
            actor=AuditActor(actor_type="user", user_id=env.ids["admin"]),
            action=AUDIT_EPOCH_SEAL_ACTION,
            resource_type=AUDIT_EPOCH_SEAL_RESOURCE,
            resource_id=uuid4(),
            request_id=uuid4(),
            metadata=AuditMetadata(
                reason_code="retention_approved", audit_epoch_seal_sha256="d" * 64
            ),
        )
    get_preview(env, execution_available=False)
    with recovery.snapshot(env.engine) as damaged:
        with pytest.raises(RecoveryBlocked, match="^missing_audit_epoch_seal$"):
            recovery.capture_record(damaged)
        with pytest.raises(RecoveryBlocked, match="^legacy_audit_epoch_seal_unsupported$"):
            recovery.check_record(legacy, damaged)


@pytest.mark.parametrize("marker", ["action", "resource_type"])
def test_epoch_seal_preview_ignores_foreign_markers_and_blocks_owned_ones(
    auth_env: AuthEnvironment, marker: str
) -> None:
    env = auth_env
    signin(env)
    age_owned_chain(env)
    for scope, actor, available in (
        (env.foreign_scope, env.ids["foreign"], True),
        (env.scope, env.ids["admin"], False),
    ):
        with transaction(env.engine) as session:
            event = append_audit(
                session,
                scope,
                actor=AuditActor(actor_type="user", user_id=actor),
                action=AUDIT_EPOCH_SEAL_ACTION,
                resource_type=AUDIT_EPOCH_SEAL_RESOURCE,
                resource_id=uuid4(),
                request_id=uuid4(),
                metadata=AuditMetadata(
                    reason_code="retention_approved", audit_epoch_seal_sha256="d" * 64
                ),
            )
            # Leave one typed marker in the owned fixture and keep its chain valid.
            if marker == "action":
                event.resource_type = "user"
            else:
                event.action = "user.updated"
            event.entry_hash = hash_entry(event)
            head = session.get(AuditHead, scope.tenant_id)
            assert head is not None
            head.last_hash = event.entry_hash
        get_preview(env, execution_available=available)


def test_seal_commit_failure_rolls_back_receipt_and_audit(auth_env: AuthEnvironment) -> None:
    env = auth_env
    headers = mutation_headers(signin(env))
    age_owned_chain(env)
    plan = get_preview(env)
    payload = consent(plan)
    path = f"{SEALS}/{payload['operation_id']}"
    with env.engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE audit_epoch_seal_commit_guard (tenant_id uuid, id uuid, "
                "PRIMARY KEY (tenant_id, id))"
            )
        )
        connection.execute(
            text(
                "ALTER TABLE audit_epoch_seals ADD CONSTRAINT test_epoch_seal_commit_guard "
                "FOREIGN KEY (tenant_id,id) "
                "REFERENCES audit_epoch_seal_commit_guard (tenant_id,id) "
                "DEFERRABLE INITIALLY DEFERRED"
            )
        )
    with recovery.snapshot(env.engine) as before:
        before_bytes = recovery.capture_record(before).canonical_bytes()

    refused = env.client.post(SEALS, headers=headers, json=payload)
    assert refused.status_code == 409
    assert env.client.get(path).status_code == 404
    assert get_preview(env) == plan
    with recovery.snapshot(env.engine) as unchanged:
        assert recovery.capture_record(unchanged).canonical_bytes() == before_bytes

    with env.engine.begin() as connection:
        connection.execute(
            text("INSERT INTO audit_epoch_seal_commit_guard(tenant_id,id) VALUES (:tenant,:id)"),
            {"tenant": env.scope.tenant_id, "id": UUID(payload["operation_id"])},
        )
    committed = env.client.post(SEALS, headers=headers, json=payload)
    assert committed.status_code == 200
    assert env.client.get(path).json() == committed.json()


def test_competing_administrators_seal_only_once(auth_env: AuthEnvironment) -> None:
    env = auth_env
    with transaction(env.engine) as session:
        provision_user(
            session,
            env.scope,
            actor=AuditActor(actor_type="system"),
            user_id=uuid4(),
            username="second-admin",
            display_name="Second fictional administrator",
            password_hash=env.encoded,
            role=Role.ADMIN,
            request_id=uuid4(),
        )
    first_headers = mutation_headers(signin(env))
    with TestClient(env.app) as second, ThreadPoolExecutor(max_workers=2) as pool:
        second_headers = mutation_headers(signin(env, "second-admin", client=second))
        age_owned_chain(env)
        plan = get_preview(env)
        first_request, second_request = consent(plan), consent(plan)
        futures = [
            pool.submit(client.post, SEALS, headers=headers, json=payload)
            for client, headers, payload in (
                (env.client, first_headers, first_request),
                (second, second_headers, second_request),
            )
        ]
        results = [future.result(timeout=15) for future in futures]
    assert sorted(response.status_code for response in results) == [200, 409]
    winner = next(response.json() for response in results if response.status_code == 200)
    loser = next(response.json() for response in results if response.status_code == 409)
    assert loser["error"]["code"] == "operation_conflict"
    with transaction(env.engine) as session:
        rows = session.scalars(
            select(AuditEpochSeal).where(AuditEpochSeal.tenant_id == env.scope.tenant_id)
        ).all()
        events = session.scalars(
            select(AuditEvent).where(
                AuditEvent.tenant_id == env.scope.tenant_id,
                AuditEvent.action == AUDIT_EPOCH_SEAL_ACTION,
            )
        ).all()
        assert len(rows) == len(events) == 1
        assert rows[0].id == events[0].resource_id == UUID(winner["id"])
        assert rows[0].audit_id == events[0].id == UUID(winner["audit_id"])
