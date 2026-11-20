"""Exercise retirement visibility while retaining detector identities."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.db import transaction
from mediguard_api.investigations.models import InvestigationRetirement
from mediguard_api.retention import recovery
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.test_detection_worker import drain as network_drain
from tests.integration.test_ingestion import body, send
from tests.integration.test_investigation_expiry_review import RESOLVE, set_days
from tests.integration.test_investigation_reads import ALERTS, INCIDENTS, fetch, prepare
from tests.integration.test_sensor_gaps import drain as gap_drain
from tests.integration.test_sensor_gaps import heartbeat
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres
PREVIOUS = "0028_investigation_expiry_policy"
EXPORTS = "/api/v1/exports"
DASHBOARD = "/api/v1/dashboard/summary"


def fence(env, headers, reference, kind, version, *, hold_version=0):
    path = INCIDENTS + "/" + reference
    decision = env.client.patch(
        path + "/status",
        params={"kind": kind},
        headers=headers,
        json={"operation_id": str(uuid4()), "expected_version": version, **RESOLVE},
    )
    assert decision.status_code == 200
    basis = env.clock.now
    assert set_days(env, headers, 0, 1).status_code == 200
    env.clock.now += timedelta(days=2)
    with transaction(env.engine) as session:
        decision_fields = {
            "tenant_id": env.scope.tenant_id,
            "kind": kind,
            "incident_id": UUID(reference),
            "operation_id": uuid4(),
            "policy_version": 1,
            "retention_days": 1,
            "approved_by": env.ids["admin"],
            "investigation_version": decision.json()["resulting_version"],
            "hold_version": hold_version,
            "age_basis_at": basis,
            "retired_at": env.clock.now,
        }
        for invalid in (
            {"retention_days": 2},
            {"age_basis_at": env.clock.now},
            {"kind": "unknown"},
        ):
            with pytest.raises(IntegrityError), session.begin_nested():
                session.add(InvestigationRetirement(**(decision_fields | invalid)))
                session.flush()
        session.add(InvestigationRetirement(**decision_fields))
    return mutation_headers(signin(env))


@pytest.mark.parametrize("kind", ["network", "sensor"])
def test_retirement_is_typed_and_original_alert_evidence_survives(sensor_env, kind):
    prepare(sensor_env, collide=True)
    env = sensor_env.auth
    headers = mutation_headers(signin(env))
    client = env.client
    original = {item["kind"]: item for item in fetch(client, INCIDENTS)["items"]}
    other = "sensor" if kind == "network" else "network"
    item = original[kind]
    assert item["id"] == original[other]["id"]
    reference = item["id"]
    path = INCIDENTS + "/" + reference
    alert = fetch(client, path + "/alerts", kind=kind)["items"][0]
    alert_path = ALERTS + "/" + alert["id"]
    evidence = fetch(client, alert_path + "/evidence", kind=kind)
    if kind == "network":
        source = register(sensor_env, simulation_run_id=str(uuid4())).json()["source"]
        assert send(sensor_env, body(source)).json()["accepted_count"] == 1
    headers = fence(env, headers, reference, kind, item["version"])

    for suffix in (
        "",
        "/notes",
        "/history",
        "/alerts",
        "/assignment",
        "/retention-expiry",
        "/retention-hold",
    ):
        assert client.get(path + suffix, params={"kind": kind}).status_code == 404
    assert fetch(client, path, kind=other) == original[other]
    assert fetch(client, INCIDENTS)["items"] == [original[other]]
    assert fetch(client, DASHBOARD)["incidents"][kind] == "0"
    assert fetch(client, DASHBOARD)["incidents"][other] == "1"
    assert fetch(client, alert_path + "/incidents", kind=kind)["items"] == []
    assert fetch(client, alert_path + "/evidence", kind=kind) == evidence
    if kind == "sensor":
        assert heartbeat(sensor_env).status_code == 200
        assert gap_drain(sensor_env)
        episode = fetch(client, alert_path, kind=kind)["episode"]
        assert episode["recovery_at"] is not None
    else:
        assert network_drain(sensor_env)
        updated = fetch(client, alert_path, kind=kind)
        assert updated["match_count"] == alert["match_count"] + 1
    assert client.get(path, params={"kind": kind}).status_code == 404
    assert fetch(client, INCIDENTS)["items"] == [original[other]]
    for selected, status in ((kind, 404), (other, 200)):
        export = client.post(
            EXPORTS,
            headers=headers,
            json={"resource": "incidents", "records": [{"kind": selected, "id": reference}]},
        )
        assert export.status_code == status
    assert (
        client.patch(
            path + "/retention-hold",
            headers=headers,
            params={"kind": kind},
            json={
                "operation_id": str(uuid4()),
                "expected_investigation_version": 2,
                "expected_hold_version": 0,
                "held": True,
            },
        ).status_code
        == 404
    )


def test_manual_create_replay_and_reopen_cannot_restore_a_retired_case(auth_env):
    env = auth_env
    headers = mutation_headers(signin(env))
    client = env.client
    payload = {
        "operation_id": str(uuid4()),
        "title": "Fictional retired case",
        "summary": "Fictional material for expiry testing",
    }
    created = client.post(INCIDENTS, headers=headers, json=payload)
    assert created.status_code == 200
    reference = created.json()["incident_id"]
    with env.engine.begin() as conn:
        command.downgrade(migration_config(conn), PREVIOUS)
        command.upgrade(migration_config(conn), "head")
        command.check(migration_config(conn))
    assert client.post(INCIDENTS, headers=headers, json=payload).json() == created.json()
    hold_path = f"{INCIDENTS}/{reference}/retention-hold"
    hold_receipts = []
    for version, held in enumerate((True, False)):
        hold = client.patch(
            hold_path,
            headers=headers,
            params={"kind": "manual"},
            json={
                "operation_id": str(uuid4()),
                "expected_investigation_version": 1,
                "expected_hold_version": version,
                "held": held,
            },
        )
        assert hold.status_code == 200
        hold_receipts.append(hold.json())
    headers = fence(env, headers, reference, "manual", 1, hold_version=2)
    for receipt in hold_receipts:
        receipt_path = f"{hold_path}/operations/{receipt['operation_id']}"
        assert fetch(client, receipt_path, kind="manual") == receipt
    assert client.post(INCIDENTS, headers=headers, json=payload).status_code == 404
    assert (
        client.post(
            INCIDENTS, headers=headers, json={**payload, "title": "Fictional changed title"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            INCIDENTS + "/" + reference + "/reopen",
            headers=headers,
            params={"kind": "manual"},
            json={
                "operation_id": str(uuid4()),
                "expected_version": 2,
                "rationale": "Fictional case reopened",
            },
        ).status_code
        == 404
    )
    assert fetch(client, INCIDENTS)["items"] == []

    with recovery.snapshot(env.engine) as candidate:
        with pytest.raises(
            recovery.RecoveryBlocked, match="investigation_retirement_audit_mismatch"
        ):
            recovery.capture_record(candidate)
    with pytest.raises(RuntimeError, match="Investigation retirement history"):
        with env.engine.begin() as conn:
            command.downgrade(migration_config(conn), PREVIOUS)
