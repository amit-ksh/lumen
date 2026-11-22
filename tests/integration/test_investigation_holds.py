"""Prove investigation hold authority and preserve the human workflow."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import AuditActor, AuditMetadata, append_audit, verify_chain
from mediguard_api.db import transaction
from mediguard_api.investigations.models import InvestigationHoldRevision, ManualIncident
from mediguard_api.retention import recovery
from mediguard_api.retention.recovery_record import RecoveryRecord, TenantRecord
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_investigation_reads import INCIDENTS, fetch, prepare

pytestmark = pytest.mark.postgres
ACTION = "incident.retention_hold_changed"
OLD_SCHEMA = "0026_saved_filter_retention"


def create(env, headers):
    response = env.client.post(
        INCIDENTS,
        headers=headers,
        json={
            "operation_id": str(uuid4()),
            "title": "Synthetic hold case",
            "summary": "Human investigation of reviewed synthetic metadata.",
        },
    )
    assert response.status_code == 200
    return INCIDENTS + "/" + response.json()["incident_id"]


def intent(held=True, hold_version=0, case_version=1):
    return {
        "held": held,
        "expected_hold_version": hold_version,
        "expected_investigation_version": case_version,
        "operation_id": str(uuid4()),
    }


def change(env, headers, path, payload, kind="manual"):
    return env.client.patch(
        path + "/retention-hold",
        params={"kind": kind},
        headers=headers,
        json=payload,
    )


def view(env, path, kind="manual"):
    return fetch(env.client, path + "/retention-hold", kind=kind)


def workflow(env, headers, path, endpoint, method, version, fields):
    response = env.client.request(
        method,
        path + "/" + endpoint,
        params={"kind": "manual"},
        headers=headers,
        json={"operation_id": str(uuid4()), "expected_version": version, **fields},
    )
    assert response.status_code == 200
    return response.json()


def test_hold_survives_resolution_reopen_and_reclose_and_blocks_age_until_release(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    path = create(env, headers)
    default = view(env, path)
    assert default["status"] == "open" and default["hold_version"] == 0
    assert not default["held"] and default["closed_at"] is default["retention_age_basis_at"] is None
    assert default["latest_change"] is None
    initial = intent()
    applied = change(env, headers, path, initial)
    assert applied.status_code == 200
    original = applied.json()
    assert original["version"] == original["investigation_version"] == 1
    assert view(env, path)["latest_change"] == original
    assert change(env, headers, path, {**initial, "held": False}).status_code == 409
    assert change(env, headers, path, intent(hold_version=1)).json()["error"]["code"] == "no_change"

    reason = {"status": "resolved", "rationale": "Human review of synthetic evidence is complete"}
    env.clock.now += timedelta(seconds=1)
    assert workflow(env, headers, path, "status", "PATCH", 1, reason)["resulting_version"] == 2
    closed = view(env, path)
    assert closed["status"] == "resolved" and closed["closed_at"] is not None
    assert closed["held"] and closed["retention_age_basis_at"] is None
    assert (
        change(env, headers, path, intent(False, 1, 1)).json()["error"]["code"]
        == "version_conflict"
    )

    env.clock.now += timedelta(seconds=1)
    workflow(
        env, headers, path, "reopen", "POST", 2, {"rationale": "New synthetic review required"}
    )
    reopened = view(env, path)
    assert reopened["status"] == "open" and reopened["closed_at"] is None and reopened["held"]
    env.clock.now += timedelta(seconds=1)
    workflow(env, headers, path, "status", "PATCH", 3, reason)
    reclosed = view(env, path)
    assert reclosed["closed_at"] > closed["closed_at"]
    env.clock.now += timedelta(seconds=1)
    release = change(env, headers, path, intent(False, 1, 4))
    assert release.status_code == 200 and not release.json()["held"]
    current = view(env, path)
    assert current["hold_version"] == 2 and current["investigation_version"] == 4
    assert (
        current["status"] == "resolved"
        and current["retention_age_basis_at"] == release.json()["changed_at"]
    )

    env.clock.now += timedelta(seconds=1)
    note = workflow(env, headers, path, "notes", "POST", 4, {"body": "Additional synthetic review"})
    assert note["resulting_version"] == 5
    later = view(env, path)
    assert later["closed_at"] == current["closed_at"]
    assert later["retention_age_basis_at"] == note["recorded_at"]
    assert change(env, headers, path, initial).json() == original
    receipt_path = path + "/retention-hold/operations/" + original["operation_id"]
    assert fetch(env.client, receipt_path, kind="manual") == original
    with transaction(env.engine) as session:
        assert verify_chain(session, env.scope).valid
        rows = session.scalars(select(AuditEvent).where(AuditEvent.action == ACTION)).all()
        assert {str(row.resource_id) for row in rows} == {
            original["operation_id"],
            release.json()["operation_id"],
        }


def test_hold_checks_current_administrator_tenant_kind_case_and_csrf(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    path, other_path = create(env, headers), create(env, headers)
    base = path + "/retention-hold"
    assert env.client.get(base + "?kind=manual&kind=manual").status_code == 422
    assert env.client.patch(base + "?kind=manual", json=intent()).status_code == 403
    assert change(env, headers, path, {**intent(), "held": "true"}).status_code == 422
    assert (
        change(
            env, headers, path, {**intent(), "tenant_id": str(env.foreign_scope.tenant_id)}
        ).status_code
        == 422
    )
    assert change(env, headers, path, intent(), kind="sensor").status_code == 404
    approved = change(env, headers, path, intent())
    assert approved.status_code == 200
    operation = approved.json()["operation_id"]
    receipt = base + "/operations/" + operation
    assert (
        env.client.get(
            other_path + "/retention-hold/operations/" + operation, params={"kind": "manual"}
        ).status_code
        == 404
    )

    for role in ("viewer", "analyst"):
        denied = mutation_headers(signin(env, role))
        assert env.client.get(base, params={"kind": "manual"}).status_code == 403
        assert change(env, denied, path, intent(False, 1)).status_code == 403
        assert env.client.get(receipt, params={"kind": "manual"}).status_code == 403

    foreign = mutation_headers(signin(env, "foreign", tenant="lab-b"))
    foreign_path = create(env, foreign)
    assert env.client.get(base, params={"kind": "manual"}).status_code == 404
    assert env.client.get(receipt, params={"kind": "manual"}).status_code == 404
    assert change(env, foreign, path, intent(False, 1)).status_code == 404
    assert (
        change(env, foreign, foreign_path, {**intent(), "operation_id": operation}).status_code
        == 200
    )

    with pytest.raises(IntegrityError) as wrong_parent:
        with transaction(env.engine) as session:
            session.add(
                InvestigationHoldRevision(
                    tenant_id=env.foreign_scope.tenant_id,
                    kind="manual",
                    incident_id=UUID(path.rsplit("/", 1)[-1]),
                    version=1,
                    investigation_version=1,
                    operation_id=uuid4(),
                    actor_id=env.ids["foreign"],
                    held=True,
                    changed_at=env.clock(),
                )
            )
            session.flush()
    assert wrong_parent.value.orig.sqlstate == "23503"


@pytest.mark.parametrize("kind", ["network", "sensor"])
def test_automatic_investigation_kinds_use_the_same_human_hold(sensor_env, kind):
    prepare(sensor_env)
    env = sensor_env.auth
    headers = mutation_headers(signin(env))
    item = fetch(env.client, INCIDENTS, kind=kind)["items"][0]
    path = INCIDENTS + "/" + item["id"]
    previous = view(env, path, kind)
    assert previous["investigation_version"] == item["version"]
    recorded = change(env, headers, path, intent(case_version=item["version"]), kind=kind)
    assert recorded.status_code == 200 and recorded.json()["kind"] == kind
    current = view(env, path, kind)
    assert current["held"] and current["status"] == previous["status"]
    assert current["investigation_version"] == previous["investigation_version"]
    with recovery.snapshot(env.engine) as snapshot:
        record = recovery.capture_record(snapshot)
        assert recovery.check_record(record, snapshot).active_investigation_hold_count == 1


def test_exact_concurrent_retry_records_once_and_rejects_backward_clock(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    path = create(env, headers)
    env.clock.now += timedelta(seconds=2)
    payload = intent()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(change, env, headers, path, payload) for _ in range(2)]
        first, second = (result.result(timeout=10) for result in results)
    assert first.status_code == second.status_code == 200 and first.json() == second.json()
    env.clock.now -= timedelta(seconds=1)
    assert change(env, headers, path, intent(False, 1)).status_code == 503
    with transaction(env.engine) as session:
        assert session.scalar(select(func.count()).select_from(InvestigationHoldRevision)) == 1
        assert (
            session.scalar(
                select(func.count()).select_from(AuditEvent).where(AuditEvent.action == ACTION)
            )
            == 1
        )


@pytest.mark.parametrize("deferred", [False, True])
def test_hold_and_audit_roll_back_together(auth_env, deferred):
    env = auth_env
    headers = mutation_headers(signin(env))
    path = create(env, headers)
    before = view(env, path)
    payload = intent()
    with env.engine.begin() as connection:
        if deferred:
            connection.exec_driver_sql("CREATE TABLE hold_test_operations (id uuid PRIMARY KEY)")
            connection.exec_driver_sql(
                "ALTER TABLE investigation_hold_revisions ADD CONSTRAINT force_hold_failure "
                "FOREIGN KEY (operation_id) REFERENCES hold_test_operations (id) "
                "DEFERRABLE INITIALLY DEFERRED"
            )
        else:
            connection.exec_driver_sql(
                "ALTER TABLE audit_events ADD CONSTRAINT force_hold_failure "
                "CHECK (action <> 'incident.retention_hold_changed')"
            )
    failed = change(env, headers, path, payload)
    assert failed.status_code == 409
    assert view(env, path) == before
    with transaction(env.engine) as session:
        assert session.scalar(select(AuditEvent.id).where(AuditEvent.action == ACTION)) is None
        assert verify_chain(session, env.scope).valid
    with env.engine.begin() as connection:
        table = "investigation_hold_revisions" if deferred else "audit_events"
        connection.exec_driver_sql(f"ALTER TABLE {table} DROP CONSTRAINT force_hold_failure")
    retried = change(env, headers, path, payload)
    assert retried.status_code == 200


def test_migration_preserves_previous_case_and_blocks_loss_after_hold_audit(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    path = create(env, headers)
    with env.engine.begin() as connection:
        query = select(ManualIncident.id, ManualIncident.version, ManualIncident.status)
        before = connection.execute(query).one()
        command.downgrade(migration_config(connection), OLD_SCHEMA)
        assert connection.execute(query).one() == before
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
        assert connection.execute(query).one() == before
    assert change(env, headers, path, intent()).status_code == 200
    with recovery.snapshot(env.engine) as reference:
        record = recovery.capture_record(reference)
        assert recovery.check_record(record, reference).investigation_hold_count == 1
    with env.engine.begin() as connection:
        connection.execute(delete(InvestigationHoldRevision))
    with recovery.snapshot(env.engine) as candidate:
        with pytest.raises(recovery.RecoveryBlocked, match="missing_investigation_hold_revision"):
            recovery.capture_record(candidate)
        with pytest.raises(recovery.RecoveryBlocked, match="missing_investigation_hold_revision"):
            recovery.check_record(record, candidate)
    with pytest.raises(RuntimeError, match="Investigation hold history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), OLD_SCHEMA)


def test_recovery_requires_both_hold_decisions_and_their_exact_values(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    path = create(env, headers)
    with recovery.snapshot(env.engine) as before:
        previous = recovery.capture_record(before)
        assert previous.version == 9
        assert recovery.check_record(previous, before).investigation_hold_count == 0
        assert recovery.check_record(version_five(previous), before).investigation_hold_count == 0
        assert change(env, headers, path, intent()).status_code == 200
        with recovery.snapshot(env.engine) as active:
            held = recovery.capture_record(active)
            legacy = version_five(held)
            for candidate in (active, before):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="investigation_hold_record_required"
                ):
                    recovery.check_record(legacy, candidate)
            assert recovery.check_record(held, active).active_investigation_hold_count == 1
            assert recovery.check_coverage(active, active).investigation_hold_count == 1
            with pytest.raises(
                recovery.RecoveryBlocked, match="missing_investigation_hold_revision"
            ):
                recovery.check_record(held, before)
            env.clock.now += timedelta(seconds=1)
            assert change(env, headers, path, intent(False, 1)).status_code == 200
            with recovery.snapshot(env.engine) as released:
                record = recovery.capture_record(released)
                coverage = recovery.check_record(record, released)
                assert coverage.investigation_hold_count == 2
                assert coverage.active_investigation_hold_count == 0
                with pytest.raises(
                    recovery.RecoveryBlocked, match="missing_investigation_hold_revision"
                ):
                    recovery.check_record(record, active)
                with pytest.raises(
                    recovery.RecoveryBlocked, match="missing_investigation_hold_revision"
                ):
                    recovery.check_coverage(released, active)
                with transaction(env.engine) as session:
                    revision = session.scalar(
                        select(InvestigationHoldRevision).where(
                            InvestigationHoldRevision.tenant_id == env.scope.tenant_id,
                            InvestigationHoldRevision.version == 2,
                        )
                    )
                    assert revision is not None
                    revision.changed_at += timedelta(microseconds=1)
                with recovery.snapshot(env.engine) as altered:
                    for verify, trusted in (
                        (recovery.check_record, record),
                        (recovery.check_coverage, released),
                    ):
                        with pytest.raises(
                            recovery.RecoveryBlocked, match="investigation_hold_revision_mismatch"
                        ):
                            verify(trusted, altered)


def version_five(record):
    return RecoveryRecord(
        version=5,
        tenants=tuple(
            TenantRecord.model_validate(
                entry.model_dump(
                    exclude={
                        "investigation_hold_count",
                        "investigation_hold_sha256",
                        "investigation_retirement_count",
                        "positive_expiry_count",
                        "positive_expiry_sha256",
                        "investigation_retirement_sha256",
                    }
                )
            )
            for entry in record.tenants
        ),
    )


@pytest.mark.parametrize(
    ("corruption", "reason"),
    [
        ("wrong_actor", "investigation_hold_audit_mismatch"),
        ("wrong_reviewed_version", "investigation_hold_case_mismatch"),
        ("early_decision", "investigation_hold_case_mismatch"),
        ("sequence_gap", "investigation_hold_history_mismatch"),
        ("not_released", "investigation_hold_history_mismatch"),
        ("duplicate_audit", "investigation_hold_audit_mismatch"),
    ],
)
def test_capture_refuses_invalid_hold_history(auth_env, corruption, reason):
    env = auth_env
    headers = mutation_headers(signin(env))
    path = create(env, headers)
    assert change(env, headers, path, intent()).status_code == 200
    env.clock.now += timedelta(seconds=1)
    assert change(env, headers, path, intent(False, 1)).status_code == 200
    with transaction(env.engine) as session:
        incident_id = UUID(path.rsplit("/", 1)[-1])
        row = session.get(
            InvestigationHoldRevision, (env.scope.tenant_id, "manual", incident_id, 2)
        )
        assert row is not None
        if corruption == "wrong_actor":
            row.actor_id = env.ids["viewer"]
        elif corruption == "wrong_reviewed_version":
            row.investigation_version = 2
        elif corruption == "early_decision":
            row.changed_at -= timedelta(seconds=2)
        elif corruption == "sequence_gap":
            row.version = 3
        elif corruption == "not_released":
            row.held = True
        else:
            append_audit(
                session,
                env.scope,
                actor=AuditActor(actor_type="user", user_id=row.actor_id),
                action=ACTION,
                resource_type="investigation_retention_hold",
                resource_id=row.operation_id,
                request_id=uuid4(),
                metadata=AuditMetadata(
                    fields_changed=("held", "version"), reason_code="user_requested"
                ),
            )
    with recovery.snapshot(env.engine) as snapshot:
        with pytest.raises(recovery.RecoveryBlocked, match=reason):
            recovery.capture_record(snapshot)


def test_hold_recovery_compares_instants_across_repeated_local_hour(auth_env):
    env = auth_env
    env.clock.now = datetime(2026, 11, 1, 5, 59, 59, tzinfo=UTC)
    headers = mutation_headers(signin(env))
    path = create(env, headers)
    assert change(env, headers, path, intent()).status_code == 200
    zone = text("SET LOCAL TIME ZONE 'America/New_York'")
    key = (env.scope.tenant_id, "manual", UUID(path.rsplit("/", 1)[-1]), 1)
    with recovery.snapshot(env.engine) as reference:
        reference.execute(zone)
        old = recovery.capture_record(reference)
        with transaction(env.engine) as session:
            hold = session.get(InvestigationHoldRevision, key)
            assert hold is not None
            hold.changed_at += timedelta(hours=1)
        with recovery.snapshot(env.engine) as altered:
            altered.execute(zone)
            for verify, trusted in (
                (recovery.check_record, old),
                (recovery.check_coverage, reference),
            ):
                with pytest.raises(
                    recovery.RecoveryBlocked, match="investigation_hold_revision_mismatch"
                ):
                    verify(trusted, altered)
    with transaction(env.engine) as session:
        hold = session.get(InvestigationHoldRevision, key)
        assert hold is not None
        hold.changed_at = env.clock.now
    env.clock.now += timedelta(seconds=2)
    assert change(env, headers, path, intent(False, 1)).status_code == 200
    with recovery.snapshot(env.engine) as reference, recovery.snapshot(env.engine) as local:
        local.execute(zone)
        trusted = recovery.capture_record(reference)
        assert recovery.capture_record(local).canonical_bytes() == trusted.canonical_bytes()
        assert recovery.check_coverage(reference, local).investigation_hold_count == 2
        assert recovery.check_record(trusted, local).active_investigation_hold_count == 0
