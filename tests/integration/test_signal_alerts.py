"""Unified signal alerts (ADR-0060): DNS-001 through the one human workflow path."""

import json
from uuid import uuid4

import pytest
from alembic import command
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.investigations.models import InvestigationHandle
from mediguard_api.signals.models import (
    SignalAlert,
    SignalAlertEvidence,
    SignalIncident,
    SignalIncidentAlert,
)
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.dns_support import (
    APPROVED,
    BASE_TS,
    body,
    configure,
    enable,
    fixture_rows,
    row_for,
    send,
)

pytestmark = pytest.mark.postgres
ALERTS = "/api/v1/alerts"
INCIDENTS = "/api/v1/incidents"


def seed(env):
    device = configure(env)
    enable(env)
    receipt = send(env, body(fixture_rows("dns-v1-positive")))
    assert receipt.status_code == 200, receipt.text
    return device


def one(env):
    alerts = env.auth.client.get(ALERTS, params={"kind": "signal"}).json()["items"]
    incidents = env.auth.client.get(INCIDENTS, params={"kind": "signal"}).json()["items"]
    assert len(alerts) == 1 and len(incidents) == 1
    return alerts[0], incidents[0]


def write(env, path, payload, *, method="POST", kind="signal"):
    return env.auth.client.request(
        method, path, params={"kind": kind}, headers=mutation_headers(env.info), json=payload
    )


def test_dns_001_appears_in_the_unified_lists_and_detail_with_separate_confidences(sensor_env):
    env = sensor_env
    device = seed(env)
    alert, incident = one(env)
    assert alert["kind"] == "signal" and alert["family"] == "dns"
    assert (alert["severity"], alert["evidence_confidence"], alert["identity_confidence"]) == (
        "low",
        "high",
        "high",
    )
    assert alert["time_basis"] == "source_event_time" and alert["device_id"] == str(device)
    assert alert["subject_kind"] == "device" and alert["match_count"] == 3
    assert incident["kind"] == "signal" and incident["alert_count"] == 1
    assert incident["status"] == "open" and incident["version"] == 1
    assert incident["time_basis"] == "source_event_time"
    # The mixed list carries the same alert, filtered by rule, device, severity and sensor.
    for params in (
        {"rule_id": "DNS-001"},
        {"device_id": str(device)},
        {"severity": "low"},
        {"sensor_id": env.sensor["id"]},
        {"kind": "signal", "rule_id": "DNS-001"},
    ):
        items = env.auth.client.get(ALERTS, params=params).json()["items"]
        assert [item["id"] for item in items] == [alert["id"]], params
    for params in (
        {"rule_id": "NET-001"},
        {"kind": "network"},
        {"severity": "medium"},
        {"sensor_id": str(uuid4())},
    ):
        assert env.auth.client.get(ALERTS, params=params).json()["items"] == [], params
    for params in ({"rule_id": "DNS-001"}, {"device_id": str(device)}, {"status": "open"}):
        items = env.auth.client.get(INCIDENTS, params=params).json()["items"]
        assert [item["id"] for item in items] == [incident["id"]], params
    members = env.auth.client.get(
        f"{INCIDENTS}/{incident['id']}/alerts", params={"kind": "signal"}
    ).json()["items"]
    assert [item["id"] for item in members] == [alert["id"]]
    parents = env.auth.client.get(
        f"{ALERTS}/{alert['id']}/incidents", params={"kind": "signal"}
    ).json()["items"]
    assert [item["id"] for item in parents] == [incident["id"]]
    snapshots = env.auth.client.get(
        f"{ALERTS}/{alert['id']}/failure-snapshots", params={"kind": "signal"}
    ).json()
    assert snapshots["applicable"] is False


def test_analyst_sees_names_as_text_and_viewer_gets_withheld_evidence(sensor_env):
    env = sensor_env
    seed(env)
    alert, incident = one(env)
    path = f"{ALERTS}/{alert['id']}/evidence"
    page = env.auth.client.get(path, params={"kind": "signal", "limit": 2}).json()
    assert page["total_matches"] == 3 and len(page["items"]) == 2 and page["next_cursor"]
    rest = env.auth.client.get(
        path, params={"kind": "signal", "limit": 2, "after": page["next_cursor"]}
    ).json()
    shown = [item for part in (page, rest) for item in part["items"]]
    assert len({item["observation_id"] for item in shown}) == 3 and rest["next_cursor"] is None
    assert all(item["names_withheld"] is False for item in shown)
    assert {item["query"] for item in shown} == {
        "updates.vendor-lab.test",
        "evilcorp.example.test",
        "corp.example.test.vendor-lab.test",
    }
    assert all(
        item["approved_domains"] == [APPROVED] and item["kind"] == "dns_observation"
        for item in shown
    )
    env.auth.client.cookies.clear()
    signin(env.auth, "viewer")
    withheld = env.auth.client.get(path, params={"kind": "signal"})
    assert withheld.status_code == 200, withheld.text
    assert all(item["names_withheld"] is True for item in withheld.json()["items"])
    assert not any(name in withheld.text for name in ("vendor-lab", "evilcorp", APPROVED))
    assert all(
        item["query"] is None and item["answers"] is None and item["approved_domains"] is None
        for item in withheld.json()["items"]
    )
    # The bundle and the CSV never carry a name for any role.
    bundle = env.auth.client.get(
        f"{INCIDENTS}/{incident['id']}/evidence-bundle", params={"kind": "signal"}
    )
    assert bundle.status_code == 200, bundle.text
    assert not any(name in bundle.text for name in ("vendor-lab", "evilcorp", APPROVED))
    facts = bundle.json()["minimized_evidence"]
    assert facts["case"]["kind"] == "signal" and facts["case"]["time_basis"] == "source_event_time"
    assert facts["alerts"][0]["kind"] == "signal" and facts["alerts"][0]["evidence_names_excluded"]
    assert facts["alerts"][0]["total_matches"] == 3 and facts["events"] == []


def test_signal_incident_takes_the_human_workflow_and_manual_attachment(sensor_env):
    env = sensor_env
    seed(env)
    alert, incident = one(env)
    path = f"{INCIDENTS}/{incident['id']}"
    version = 1
    note = write(
        env,
        path + "/notes",
        {"operation_id": str(uuid4()), "expected_version": version, "body": "Reviewed by hand."},
    )
    assert note.status_code == 200, note.text
    version += 1
    assigned = write(
        env,
        path + "/assignment",
        {
            "operation_id": str(uuid4()),
            "expected_version": version,
            "rationale": "Assign human investigation to a lab analyst",
            "assigned_user_id": str(env.auth.ids["analyst"]),
        },
        method="PATCH",
    )
    assert assigned.status_code == 200, assigned.text
    version += 1
    for status in ("under_review", "resolved"):
        response = write(
            env,
            path + "/status",
            {
                "operation_id": str(uuid4()),
                "expected_version": version,
                "rationale": "Human review of synthetic evidence completed",
                "status": status,
            },
            method="PATCH",
        )
        assert response.status_code == 200, response.text
        version += 1
    current = env.auth.client.get(path, params={"kind": "signal"}).json()
    assert current["status"] == "resolved" and current["version"] == version
    # A later automatic match in the same bucket never changes the human disposition.
    later = [row_for(9, "late.vendor-lab.test", ts=BASE_TS + 130)]
    assert send(env, body(later)).json()["accepted_count"] == 1
    after = env.auth.client.get(path, params={"kind": "signal"}).json()
    assert after["status"] == "resolved" and after["version"] == version
    assert after["assigned_user_id"] == str(env.auth.ids["analyst"])
    assert after["alert_count"] == 1
    assert (
        env.auth.client.get(f"{ALERTS}/{alert['id']}", params={"kind": "signal"}).json()[
            "match_count"
        ]
        == 4
    )
    history = env.auth.client.get(path + "/history", params={"kind": "signal"}).json()
    assert [item["action"] for item in history["items"]] == [
        "status_changed",
        "status_changed",
        "assigned",
        "noted",
    ]
    assert history["anchor"]["provenance"] == "registered_state"
    # Retention hold uses the same typed handle.
    hold = env.auth.client.patch(
        path + "/retention-hold",
        params={"kind": "signal"},
        headers=mutation_headers(env.info),
        json={
            "held": True,
            "expected_hold_version": 0,
            "expected_investigation_version": version,
            "operation_id": str(uuid4()),
        },
    )
    assert hold.status_code == 200, hold.text
    # A manual investigation may attach the signal alert, in a typed link.
    created = env.auth.client.post(
        INCIDENTS,
        headers=mutation_headers(env.info),
        json={
            "operation_id": str(uuid4()),
            "title": "Manual signal review",
            "summary": "Human review of a synthetic signal alert.",
        },
    ).json()
    manual = f"{INCIDENTS}/{created['incident_id']}"
    attached = write(
        env,
        manual + "/alerts",
        {
            "operation_id": str(uuid4()),
            "expected_version": 1,
            "rationale": "Correlate the synthetic signal alert by hand",
            "alert_kind": "signal",
            "alert_id": alert["id"],
        },
        kind="manual",
    )
    assert attached.status_code == 200, attached.text
    case = env.auth.client.get(manual, params={"kind": "manual"}).json()
    assert case["alert_count"] == 1 and case["severity_max"] == "low"
    members = env.auth.client.get(manual + "/alerts", params={"kind": "manual"}).json()["items"]
    assert [(item["kind"], item["id"]) for item in members] == [("signal", alert["id"])]
    related = env.auth.client.get(
        f"{ALERTS}/{alert['id']}/incidents", params={"kind": "signal"}
    ).json()["items"]
    assert {item["kind"] for item in related} == {"signal", "manual"}
    # Manual incident filters reach the signal alert.
    found = env.auth.client.get(INCIDENTS, params={"rule_id": "DNS-001", "kind": "manual"})
    assert [item["id"] for item in found.json()["items"]] == [created["incident_id"]]
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid


def test_export_assistance_saved_filter_and_dashboard_include_the_signal_kind(sensor_env):
    env = sensor_env
    seed(env)
    alert, incident = one(env)
    headers = mutation_headers(env.info)
    exported = env.auth.client.post(
        "/api/v1/exports",
        headers=headers,
        json={"resource": "incidents", "records": [{"kind": "signal", "id": incident["id"]}]},
    )
    assert exported.status_code == 200, exported.text
    csv_text = exported.json()["csv_content"]
    assert "'signal" in csv_text and "'source_event_time" in csv_text
    assert not any(name in csv_text for name in ("vendor-lab", "evilcorp"))
    assistance = env.auth.client.post(
        f"{INCIDENTS}/{incident['id']}/assistance", params={"kind": "signal"}, headers=headers
    )
    assert assistance.status_code == 200, assistance.text
    analysis = assistance.json()["analysis"]
    assert analysis["mode"] == "deterministic" and analysis["reason"] == "disabled"
    assert "vendor-lab" not in assistance.text and "not established cause" in assistance.text
    saved = env.auth.client.post(
        "/api/v1/saved-filters",
        headers=headers,
        json={
            "name": "Signal alerts",
            "selection": {
                "resource": "alerts",
                "filters": {"kind": "signal", "rule_id": "DNS-001"},
            },
        },
    )
    assert saved.status_code == 201, saved.text
    assert saved.json()["schema_version"] == 1
    summary = env.auth.client.get("/api/v1/dashboard/summary").json()
    assert summary["alerts"]["signal"] == "1" and summary["alerts"]["total"] == "1"
    assert summary["incidents"]["signal"] == "1" and summary["incidents"]["total"] == "1"
    assert summary["alerts"]["low"] == "1" and summary["alerts"]["medium"] == "0"
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
    assert alert["id"]


def test_replay_creates_no_duplicate_alerts_evidence_incidents_or_links(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    payload = body(fixture_rows("dns-v1-positive"))
    assert send(env, payload).status_code == 200
    with transaction(env.auth.engine) as session:
        before = [
            session.scalar(select(func.count()).select_from(model))
            for model in (
                SignalAlert,
                SignalAlertEvidence,
                SignalIncident,
                SignalIncidentAlert,
                InvestigationHandle,
                AuditEvent,
            )
        ]
    for _ in range(2):
        replay = send(env, payload).json()
        assert replay["duplicate_count"] == 3 and replay["accepted_count"] == 0
    with transaction(env.auth.engine) as session:
        after = [
            session.scalar(select(func.count()).select_from(model))
            for model in (
                SignalAlert,
                SignalAlertEvidence,
                SignalIncident,
                SignalIncidentAlert,
                InvestigationHandle,
                AuditEvent,
            )
        ]
    assert after == before and before[:5] == [1, 3, 1, 1, 1]


def test_new_bucket_makes_a_new_alert_and_a_new_incident(sensor_env):
    env = sensor_env
    configure(env)
    enable(env)
    rows = [
        row_for(1, "a.vendor-lab.test", ts=BASE_TS + 10),
        row_for(2, "b.vendor-lab.test", ts=BASE_TS + 20),
        row_for(3, "c.vendor-lab.test", ts=BASE_TS + 400),
    ]
    assert send(env, body(rows)).json()["accepted_count"] == 3
    alerts = env.auth.client.get(ALERTS, params={"kind": "signal"}).json()["items"]
    incidents = env.auth.client.get(INCIDENTS, params={"kind": "signal"}).json()["items"]
    assert sorted(item["match_count"] for item in alerts) == [1, 2]
    assert sorted(item["alert_count"] for item in incidents) == [1, 1]


# ------------------------------------------------------------------ authorization and tenancy


def test_foreign_tenant_gets_404_for_every_signal_resource(sensor_env):
    env = sensor_env
    seed(env)
    alert, incident = one(env)
    env.auth.client.cookies.clear()
    info = signin(env.auth, "foreign", tenant="lab-b")
    client = env.auth.client
    kind = {"kind": "signal"}
    for target in (
        f"{ALERTS}/{alert['id']}",
        f"{ALERTS}/{alert['id']}/evidence",
        f"{ALERTS}/{alert['id']}/failure-snapshots",
        f"{ALERTS}/{alert['id']}/incidents",
        f"{INCIDENTS}/{incident['id']}",
        f"{INCIDENTS}/{incident['id']}/alerts",
        f"{INCIDENTS}/{incident['id']}/notes",
        f"{INCIDENTS}/{incident['id']}/history",
        f"{INCIDENTS}/{incident['id']}/assignment",
        f"{INCIDENTS}/{incident['id']}/retention-hold",
        f"{INCIDENTS}/{incident['id']}/evidence-bundle",
    ):
        assert client.get(target, params=kind).status_code == 404, target
    assert client.get(ALERTS, params=kind).json()["items"] == []
    assert client.get(INCIDENTS, params=kind).json()["items"] == []
    note = client.post(
        f"{INCIDENTS}/{incident['id']}/notes",
        params=kind,
        headers=mutation_headers(info),
        json={"operation_id": str(uuid4()), "expected_version": 1, "body": "Foreign note"},
    )
    assert note.status_code == 404
    assistance = client.post(
        f"{INCIDENTS}/{incident['id']}/assistance", params=kind, headers=mutation_headers(info)
    )
    assert assistance.status_code == 404
    export = client.post(
        "/api/v1/exports",
        headers=mutation_headers(info),
        json={"resource": "incidents", "records": [{"kind": "signal", "id": incident["id"]}]},
    )
    assert export.status_code == 404 and "csv_content" not in export.text
    attach = client.post(
        INCIDENTS,
        headers=mutation_headers(info),
        json={
            "operation_id": str(uuid4()),
            "title": "Foreign manual",
            "summary": "A foreign tenant manual investigation.",
        },
    ).json()
    foreign_attach = client.post(
        f"{INCIDENTS}/{attach['incident_id']}/alerts",
        params={"kind": "manual"},
        headers=mutation_headers(info),
        json={
            "operation_id": str(uuid4()),
            "expected_version": 1,
            "rationale": "Attempt to attach another tenant's alert",
            "alert_kind": "signal",
            "alert_id": alert["id"],
        },
    )
    assert foreign_attach.status_code == 404


def test_viewer_cannot_mutate_signal_incidents_and_csrf_is_required(sensor_env):
    env = sensor_env
    seed(env)
    _, incident = one(env)
    path = f"{INCIDENTS}/{incident['id']}"
    payload = {"operation_id": str(uuid4()), "expected_version": 1, "body": "Viewer note"}
    env.auth.client.cookies.clear()
    viewer = signin(env.auth, "viewer")
    denied = env.auth.client.post(
        path + "/notes", params={"kind": "signal"}, headers=mutation_headers(viewer), json=payload
    )
    assert denied.status_code == 403
    assert env.auth.client.get(path, params={"kind": "signal"}).status_code == 200
    env.auth.client.cookies.clear()
    admin = signin(env.auth)
    for missing in ("Origin", "X-CSRF-Token"):
        headers = mutation_headers(admin)
        del headers[missing]
        rejected = env.auth.client.post(
            path + "/notes", params={"kind": "signal"}, headers=headers, json=payload
        )
        assert rejected.status_code == 403
    assert env.auth.client.get(path + "/notes", params={"kind": "signal"}).json()["items"] == []


def test_database_pins_signal_classification_evidence_and_subject_shape(sensor_env):
    env = sensor_env
    seed(env)
    for statement in (
        "UPDATE signal_alerts SET severity = 'medium'",
        "UPDATE signal_alerts SET evidence_confidence = 'medium'",
        "UPDATE signal_alerts SET identity_confidence = 'unknown'",
        "UPDATE signal_alerts SET subject_kind = 'segment_address'",
        "UPDATE signal_alerts SET device_id = NULL",
        "UPDATE signal_alerts SET match_count = 0",
        "UPDATE signal_alert_evidence SET evaluation_outcome = 'not_matched'",
        "UPDATE signal_alert_evidence SET dns_observation_id = NULL",
        "UPDATE signal_incidents SET status = 'resolved'",
        "UPDATE investigation_handles SET manual_id = id WHERE kind = 'signal'",
        "DELETE FROM dns_observations",
        "DELETE FROM signal_alerts",
        "DELETE FROM signal_incidents",
    ):
        with pytest.raises(IntegrityError):
            with env.auth.engine.begin() as connection:
                connection.execute(text(statement))


# ------------------------------------------------------------------ migration


def test_upgrade_moves_dns_alerts_with_their_ids_and_downgrade_round_trips(sensor_env):
    env = sensor_env
    seed(env)
    with transaction(env.auth.engine) as session:
        alert_id = session.scalar(select(SignalAlert.id))
        evidence = sorted(
            session.scalars(select(SignalAlertEvidence.dns_observation_id)).all(), key=str
        )
        chain = verify_chain(session, env.auth.scope)
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0046_dns_observations")
    with env.auth.engine.begin() as connection:
        restored = connection.execute(text("SELECT id, match_count FROM dns_alerts")).all()
        assert [(row[0], row[1]) for row in restored] == [(alert_id, 3)]
        matches = connection.execute(text("SELECT observation_id FROM dns_alert_matches")).all()
        assert sorted((row[0] for row in matches), key=str) == evidence
        assert (
            connection.scalar(
                text("SELECT count(*) FROM investigation_handles WHERE kind = 'signal'")
            )
            == 0
        )
        assert (
            connection.scalar(
                text("SELECT count(*) FROM rule_definitions WHERE rule_id = 'DNS-001'")
            )
            == 0
        )
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(SignalAlert.id)) == alert_id
        assert (
            sorted(session.scalars(select(SignalAlertEvidence.dns_observation_id)).all(), key=str)
            == evidence
        )
        incident = session.scalar(select(SignalIncident))
        assert incident is not None and (
            incident.status,
            incident.version,
            incident.alert_count,
        ) == (
            "open",
            1,
            1,
        )
        handle = session.get(InvestigationHandle, (env.auth.scope.tenant_id, "signal", incident.id))
        assert handle is not None and handle.signal_id == incident.id
        assert handle.initial_state == {
            "status": "open",
            "version": 1,
            "assigned_user_id": None,
            "resolved_at": None,
            "resolution_reason": None,
        }
        assert verify_chain(session, env.auth.scope) == chain
    with env.auth.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
    # The migrated incident accepts human workflow with an honest registered-state anchor.
    alert, migrated = one(env)
    assert alert["id"] == str(alert_id) and migrated["status"] == "open"
    response = write(
        env,
        f"{INCIDENTS}/{migrated['id']}/notes",
        {"operation_id": str(uuid4()), "expected_version": 1, "body": "After the migration."},
    )
    assert response.status_code == 200, response.text
    history = env.auth.client.get(
        f"{INCIDENTS}/{migrated['id']}/history", params={"kind": "signal"}
    ).json()
    assert [item["action"] for item in history["items"]] == ["noted"]
    assert history["anchor"]["provenance"] == "registered_state"


def test_downgrade_refuses_when_signal_activity_exists(sensor_env):
    env = sensor_env
    seed(env)
    _, incident = one(env)
    response = write(
        env,
        f"{INCIDENTS}/{incident['id']}/notes",
        {"operation_id": str(uuid4()), "expected_version": 1, "body": "Human activity exists."},
    )
    assert response.status_code == 200, response.text
    with pytest.raises(RuntimeError, match="Signal alert activity"):
        with env.auth.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0046_dns_observations")
    with env.auth.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
    with transaction(env.auth.engine) as session:
        assert session.scalar(select(func.count()).select_from(SignalAlert)) == 1


def test_audit_rows_use_signal_resource_types_and_never_carry_names(sensor_env):
    env = sensor_env
    seed(env)
    with transaction(env.auth.engine) as session:
        rows = list(session.scalars(select(AuditEvent)))
    types = {(row.action, row.resource_type) for row in rows}
    assert ("alert.created", "signal_alert") in types
    assert ("incident.created", "signal_incident") in types
    assert not any("vendor-lab" in json.dumps(row.details, default=str) for row in rows)


def test_signal_retirement_hides_the_case_but_keeps_detector_evidence(sensor_env):
    from tests.integration.test_investigation_retirement import DASHBOARD, fence

    env = sensor_env
    seed(env)
    alert, incident = one(env)
    client = env.auth.client
    path = f"{INCIDENTS}/{incident['id']}"
    evidence = client.get(f"{ALERTS}/{alert['id']}/evidence", params={"kind": "signal"}).json()
    headers = fence(env.auth, mutation_headers(env.info), incident["id"], "signal", 1)
    for suffix in ("", "/notes", "/history", "/alerts", "/assignment", "/retention-hold"):
        assert client.get(path + suffix, params={"kind": "signal"}).status_code == 404, suffix
    assert client.get(INCIDENTS, params={"kind": "signal"}).json()["items"] == []
    assert client.get(DASHBOARD).json()["incidents"]["signal"] == "0"
    related = client.get(f"{ALERTS}/{alert['id']}/incidents", params={"kind": "signal"})
    assert related.json()["items"] == []
    again = client.get(f"{ALERTS}/{alert['id']}/evidence", params={"kind": "signal"})
    assert again.json() == evidence
    export = client.post(
        "/api/v1/exports",
        headers=headers,
        json={"resource": "incidents", "records": [{"kind": "signal", "id": incident["id"]}]},
    )
    assert export.status_code == 404
    # A later automatic match still extends the retained detector alert.
    later = send(env, body([row_for(9, "late.vendor-lab.test", ts=BASE_TS + 130)]))
    assert later.status_code == 200
    updated = client.get(f"{ALERTS}/{alert['id']}", params={"kind": "signal"}).json()
    assert updated["match_count"] == 4
    assert client.get(INCIDENTS, params={"kind": "signal"}).json()["items"] == []
