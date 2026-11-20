"""Exercise atomic investigation content removal through real auth and PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.dependencies import Administrator
from mediguard_api.db import transaction
from mediguard_api.investigations.erasure import (
    RETIRED_ACTOR,
    RETIRED_INTENT,
    RETIRED_REASON,
    RETIRED_TITLE,
    RetirementReceipt,
    RetirementRequest,
    retire,
)
from mediguard_api.investigations.models import (
    InvestigationHandle,
    InvestigationHistory,
    InvestigationNote,
    InvestigationReceipt,
    InvestigationRetirement,
    ManualIncident,
    ManualIncidentAlert,
)
from mediguard_api.investigations.registry import IncidentKind
from mediguard_api.retention import recovery
from sqlalchemy import event, select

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
ACTION = "retention.investigation_content_erased"
TEST_PATH = "/api/v1/test/investigation-erasure"
PRIVATE_CONTENT = "Fictional content reserved for the erasure regression"


def expose_for_test(env):
    @env.app.post(TEST_PATH + "/{kind}/{identifier}")
    def retire_case(
        context: Administrator, kind: IncidentKind, identifier: UUID, payload: RetirementRequest
    ) -> RetirementReceipt:
        return retire(context, kind, identifier, payload, uuid4())


def close_case(env, headers, kind, identifier, version):
    closed = env.client.patch(
        f"{INCIDENTS}/{identifier}/status",
        params={"kind": kind},
        headers=headers,
        json={"operation_id": str(uuid4()), "expected_version": version, **RESOLVE},
    )
    assert closed.status_code == 200
    return closed.json()["resulting_version"]


def reviewed_request(env, kind, identifier):
    review = fetch(env.client, f"{INCIDENTS}/{identifier}/retention-expiry", kind=kind)
    assert review["timing"] == "age_reached"
    return {
        "operation_id": str(uuid4()),
        "policy_version": review["policy_version"],
        "investigation_version": review["investigation_version"],
        "hold_version": review["hold_version"],
        "age_basis_at": review["retention_age_basis_at"],
    }


def audit_rows(env):
    with transaction(env.engine) as session:
        rows = session.execute(
            select(AuditEvent.id, AuditEvent.entry_hash)
            .where(AuditEvent.tenant_id == env.scope.tenant_id)
            .order_by(AuditEvent.sequence)
        ).all()
        assert verify_chain(session, env.scope).valid
        return rows


def test_retirement_erases_human_content_and_preserves_audited_provenance(sensor_env):
    prepare(sensor_env)
    env = sensor_env.auth
    expose_for_test(env)
    client = env.client
    headers = mutation_headers(signin(env))
    alert = fetch(client, ALERTS, kind="network")["items"][0]
    alert_path = f"{ALERTS}/{alert['id']}"
    evidence = fetch(client, alert_path + "/evidence", kind="network")
    original_groups = fetch(client, alert_path + "/incidents", kind="network")["items"]
    create = {
        "operation_id": str(uuid4()),
        "title": PRIVATE_CONTENT,
        "summary": PRIVATE_CONTENT,
    }
    result = client.post(INCIDENTS, headers=headers, json=create)
    assert result.status_code == 200
    identifier = result.json()["incident_id"]
    case_path = f"{INCIDENTS}/{identifier}"
    for version, suffix, values in (
        (
            1,
            "alerts",
            {"alert_kind": "network", "alert_id": alert["id"], "rationale": PRIVATE_CONTENT},
        ),
        (2, "notes", {"body": PRIVATE_CONTENT}),
        (
            3,
            "assignment",
            {"assigned_user_id": str(env.ids["analyst"]), "rationale": PRIVATE_CONTENT},
        ),
    ):
        result = client.request(
            "PATCH" if suffix == "assignment" else "POST",
            f"{case_path}/{suffix}",
            params={"kind": "manual"},
            headers=headers,
            json={"operation_id": str(uuid4()), "expected_version": version, **values},
        )
        assert result.status_code == 200, result.text
    hold_path = case_path + "/retention-hold"
    hold_receipts = []
    for version, held in enumerate((True, False)):
        hold = client.patch(
            hold_path,
            params={"kind": "manual"},
            headers=headers,
            json={
                "operation_id": str(uuid4()),
                "expected_investigation_version": 4,
                "expected_hold_version": version,
                "held": held,
            },
        )
        assert hold.status_code == 200, hold.text
        hold_receipts.append(hold.json())
    assert close_case(env, headers, "manual", identifier, 4) == 5
    assert set_days(env, headers, 0, 1).status_code == 200
    env.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(env))
    request = reviewed_request(env, "manual", identifier)
    before_audit = audit_rows(env)
    path = f"{TEST_PATH}/manual/{identifier}"

    stale = client.post(path, headers=headers, json={**request, "hold_version": 1})
    assert stale.status_code == 409, stale.text
    result = client.post(path, headers=headers, json=request)
    assert result.status_code == 200, result.text
    receipt = result.json()
    assert receipt["operation_id"] == request["operation_id"]
    assert receipt["age_basis_at"] == request["age_basis_at"]
    assert client.post(path, headers=headers, json=request).json() == receipt
    local_basis = datetime.fromisoformat(request["age_basis_at"]).astimezone(
        timezone(timedelta(hours=5, minutes=30))
    )
    exact = client.post(
        path, headers=headers, json={**request, "age_basis_at": local_basis.isoformat()}
    )
    assert exact.json() == receipt
    mismatch = client.post(path, headers=headers, json={**request, "policy_version": 2})
    assert mismatch.status_code == 409, mismatch.text
    assert client.get(case_path, params={"kind": "manual"}).status_code == 404
    replay = client.post(INCIDENTS, headers=headers, json=create)
    assert replay.status_code == 404, replay.text
    assert fetch(client, alert_path + "/evidence", kind="network") == evidence
    assert fetch(client, alert_path + "/incidents", kind="network")["items"] == original_groups
    for hold in hold_receipts:
        original = fetch(client, f"{hold_path}/operations/{hold['operation_id']}", kind="manual")
        assert original == hold
    after_audit = audit_rows(env)
    assert before_audit == after_audit[:-1]

    tenant, case = env.scope.tenant_id, UUID(identifier)
    with transaction(env.engine) as session:
        marker = session.get(InvestigationRetirement, (tenant, "manual", case))
        assert marker and marker.approved_by == env.ids["admin"]
        row = session.get(ManualIncident, case)
        assert row and row.status == "resolved" and row.version == 5
        assert row.assigned_user_id is None and row.alert_count == 0 and row.severity_max is None
        assert (row.title, row.summary, row.resolution_reason) == (
            RETIRED_TITLE,
            RETIRED_REASON,
            RETIRED_REASON,
        )
        handle = session.get(InvestigationHandle, (tenant, "manual", case))
        assert handle and handle.initial_state["version"] == 1
        assert not session.scalar(
            select(InvestigationNote).where(
                InvestigationNote.tenant_id == tenant, InvestigationNote.incident_id == case
            )
        )
        assert not session.scalar(
            select(ManualIncidentAlert).where(
                ManualIncidentAlert.tenant_id == tenant, ManualIncidentAlert.case_id == case
            )
        )
        histories = session.scalars(
            select(InvestigationHistory).where(
                InvestigationHistory.tenant_id == tenant, InvestigationHistory.incident_id == case
            )
        ).all()
        assert len(histories) == 5
        assert all(entry.rationale == RETIRED_REASON for entry in histories)
        assert all(entry.actor_name == RETIRED_ACTOR for entry in histories)
        assert all(entry.after_state["assigned_user_id"] is None for entry in histories)
        receipts = session.scalars(
            select(InvestigationReceipt).where(
                InvestigationReceipt.tenant_id == tenant, InvestigationReceipt.incident_id == case
            )
        ).all()
        assert len(receipts) == 5 and all(row.intent_digest == RETIRED_INTENT for row in receipts)
        audit = session.get(AuditEvent, after_audit[-1].id)
        assert (
            audit and audit.action == ACTION and str(audit.resource_id) == request["operation_id"]
        )
        assert PRIVATE_CONTENT not in str(audit.details)
    events = fetch(client, "/api/v1/audit-events", action=ACTION)["items"]
    assert len(events) == 1 and events[0]["resource_id"] == request["operation_id"]


@pytest.mark.parametrize("kind", ["network", "sensor"])
def test_worker_clock_change_invalidates_an_unchanged_human_version(sensor_env, kind):
    prepare(sensor_env, collide=True)
    env = sensor_env.auth
    expose_for_test(env)
    headers = mutation_headers(signin(env))
    case = fetch(env.client, INCIDENTS, kind=kind)["items"][0]
    identifier = case["id"]
    close_case(env, headers, kind, identifier, case["version"])
    assert set_days(env, headers, 0, 1).status_code == 200
    if kind == "network":
        source = register(sensor_env, simulation_run_id=str(uuid4())).json()["source"]
        assert send(sensor_env, body(source)).json()["accepted_count"] == 1
    env.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(env))
    request = reviewed_request(env, kind, identifier)
    if kind == "sensor":
        assert heartbeat(sensor_env).status_code == 200
        assert gap_drain(sensor_env)
    else:
        assert network_drain(sensor_env)
    case_path = f"{INCIDENTS}/{identifier}"
    current = fetch(env.client, case_path + "/retention-expiry", kind=kind)
    assert current["investigation_version"] == request["investigation_version"]
    assert current["timing"] == "age_not_reached"
    assert current["retention_age_basis_at"] != request["age_basis_at"]
    path = f"{TEST_PATH}/{kind}/{identifier}"
    stale = env.client.post(path, headers=headers, json=request)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "version_conflict"
    env.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(env))
    updated = reviewed_request(env, kind, identifier)
    alert = fetch(env.client, case_path + "/alerts", kind=kind)["items"][0]
    evidence_path = f"{ALERTS}/{alert['id']}/evidence"
    evidence = fetch(env.client, evidence_path, kind=kind)
    saved = env.client.post(path, headers=headers, json=updated)
    assert saved.status_code == 200, saved.text
    assert env.client.get(case_path, params={"kind": kind}).status_code == 404
    other = "sensor" if kind == "network" else "network"
    assert fetch(env.client, case_path, kind=other)["id"] == identifier
    assert fetch(env.client, evidence_path, kind=kind) == evidence


def test_authorization_roll_back_and_racing_exact_retry(auth_env):
    env = auth_env
    expose_for_test(env)
    client = env.client
    headers = mutation_headers(signin(env))
    opened = client.post(
        INCIDENTS,
        headers=headers,
        json={
            "operation_id": str(uuid4()),
            "title": PRIVATE_CONTENT,
            "summary": PRIVATE_CONTENT,
        },
    )
    assert opened.status_code == 200
    identifier = opened.json()["incident_id"]
    case_path = f"{INCIDENTS}/{identifier}"
    note = client.post(
        f"{case_path}/notes",
        headers=headers,
        params={"kind": "manual"},
        json={"operation_id": str(uuid4()), "expected_version": 1, "body": PRIVATE_CONTENT},
    )
    assert note.status_code == 200
    close_case(env, headers, "manual", identifier, 2)
    assert set_days(env, headers, 0, 1).status_code == 200
    env.clock.now += timedelta(days=2)
    headers = mutation_headers(signin(env))
    payload = reviewed_request(env, "manual", identifier)
    path = f"{TEST_PATH}/manual/{identifier}"
    wrong_csrf = client.post(path, headers={"Origin": headers["Origin"]}, json=payload)
    assert wrong_csrf.status_code == 403
    wrong_body = client.post(path, headers=headers, json={**payload, "tenant_id": str(uuid4())})
    assert wrong_body.status_code == 422
    impossible_clock = client.post(
        path, headers=headers, json={**payload, "age_basis_at": "9999-12-31T23:59:59-01:00"}
    )
    assert impossible_clock.status_code == 422
    for user, tenant, expected in (
        ("analyst", "lab-a", 403),
        ("viewer", "lab-a", 403),
        ("foreign", "lab-b", 404),
    ):
        actor = mutation_headers(signin(env, user, tenant=tenant))
        denied = client.post(path, headers=actor, json=payload)
        assert denied.status_code == expected, denied.text
    headers = mutation_headers(signin(env))
    before = audit_rows(env)

    def reject_approval(_mapper, _connection, audit):
        if audit.action == ACTION:
            raise RuntimeError("Synthetic audit write failure")

    event.listen(AuditEvent, "before_insert", reject_approval)
    try:
        failed = client.post(path, headers=headers, json=payload)
    finally:
        event.remove(AuditEvent, "before_insert", reject_approval)
    assert failed.status_code >= 500
    assert fetch(client, case_path, kind="manual")["title"] == PRIVATE_CONTENT
    assert fetch(client, case_path + "/notes", kind="manual")["items"][0]["body"] == PRIVATE_CONTENT
    assert audit_rows(env) == before
    with transaction(env.engine) as session:
        assert (
            session.get(InvestigationRetirement, (env.scope.tenant_id, "manual", UUID(identifier)))
            is None
        )

    with TestClient(env.app) as another, ThreadPoolExecutor(max_workers=2) as executor:
        other_headers = mutation_headers(signin(env, client=another))
        first = executor.submit(client.post, path, headers=headers, json=payload)
        second = executor.submit(another.post, path, headers=other_headers, json=payload)
        results = (first.result(), second.result())
    assert all(result.status_code == 200 for result in results)
    assert results[0].json() == results[1].json()
    assert len(fetch(client, "/api/v1/audit-events", action=ACTION)["items"]) == 1

    # Verify the independent audit fence after deliberately removing only the marker.
    with transaction(env.engine) as session:
        marker = session.get(
            InvestigationRetirement, (env.scope.tenant_id, "manual", UUID(identifier))
        )
        assert marker is not None
        session.delete(marker)
    replay = client.post(path, headers=headers, json=payload)
    assert replay.status_code == 503
    with recovery.snapshot(env.engine) as candidate:
        with pytest.raises(
            recovery.RecoveryBlocked, match="missing_investigation_retirement_receipt"
        ):
            recovery.capture_record(candidate)
    with pytest.raises(RuntimeError, match="Investigation retirement history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0029_investigation_retirement")
