from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.models import User
from mediguard_api.baselines.models import Baseline
from mediguard_api.baselines.schemas import BaselinePublish
from mediguard_api.baselines.service import publish_baseline
from mediguard_api.db import transaction
from mediguard_api.detection.gap_models import SensorGapAlert, SensorGapIncident
from mediguard_api.detection.models import (
    AlertMatch,
    IncidentAlert,
    NetworkAlert,
    NetworkIncident,
    RuleDefinition,
    RuleEvaluation,
)
from mediguard_api.detection.temporal_models import FailureWindowWitness
from mediguard_api.ingestion.models import NetworkEvent
from sqlalchemy import delete, event, inspect, select, text, update

from tests.conftest import migration_config, revision_step
from tests.integration.auth_support import signin
from tests.integration.sensor_support import bearer
from tests.integration.test_detection_worker import drain as network_drain
from tests.integration.test_detection_worker import prepare as network_prepare
from tests.integration.test_failure_windows import (
    accept,
    records,
)
from tests.integration.test_failure_windows import (
    drain as window_drain,
)
from tests.integration.test_failure_windows import (
    prepare as window_prepare,
)
from tests.integration.test_sensor_gaps import drain as gap_drain
from tests.integration.test_sensor_gaps import heartbeat

pytestmark = pytest.mark.postgres
ALERTS = "/api/v1/alerts"
INCIDENTS = "/api/v1/incidents"


def prepare(env, *, collide=False):
    source, device = network_prepare(env)
    network_drain(env)
    with transaction(env.auth.engine) as session:
        alerts = session.scalars(select(NetworkAlert).order_by(NetworkAlert.id)).all()
        incident = session.scalar(select(NetworkIncident))
        alert_id, incident_id = alerts[0].id, incident.id
    env.auth.clock.now += timedelta(seconds=181)

    def alert_collision(mapper, connection, target):
        target.id = alert_id

    def incident_collision(mapper, connection, target):
        target.id = incident_id

    if collide:
        event.listen(SensorGapAlert, "before_insert", alert_collision)
        event.listen(SensorGapIncident, "before_insert", incident_collision)
    try:
        gap_drain(env)
    finally:
        if collide:
            event.remove(SensorGapAlert, "before_insert", alert_collision)
            event.remove(SensorGapIncident, "before_insert", incident_collision)
    return source, device


def fetch(client, path, **query):
    response = client.get(path, **({"params": query} if query else {}))
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store" and "set-cookie" not in response.headers
    assert len(response.content) < 1_048_576
    return response.json()


def targets(client):
    for path, key in [(ALERTS, "alert"), (INCIDENTS, "incident")]:
        yield path
        for item in fetch(client, path)["items"]:
            target = path + "/" + item["id"] + "?kind=" + item["kind"]
            yield target
            if key == "alert":
                yield path + "/" + item["id"] + "/evidence?kind=" + item["kind"]
                yield path + "/" + item["id"] + "/failure-snapshots?kind=" + item["kind"]
            else:
                yield path + "/" + item["id"] + "/alerts?kind=" + item["kind"]


@pytest.mark.parametrize("role", ["admin", "analyst", "viewer"])
def test_all_roles_read_typed_evidence_without_raw_event_or_secret_escalation(sensor_env, role):
    env = sensor_env
    source, device = prepare(env)
    signin(env.auth, role)
    with transaction(env.auth.engine) as session:
        audit_before_reads = verify_chain(session, env.auth.scope)
    alerts = fetch(env.auth.client, ALERTS)["items"]
    incidents = fetch(env.auth.client, INCIDENTS)["items"]
    assert len(alerts) == 3 and len(incidents) == 2
    assert {a["rule_id"] for a in alerts} == {"NET-001", "NET-002", "SYS-001"}
    for target in targets(env.auth.client):
        result = fetch(env.auth.client, target)
        serialized = str(result)
        for forbidden in [
            "tenant_id",
            "accepted_credential_id",
            "record_hash",
            "lease_token",
            "zeek_json",
            "event_fingerprint",
            "origin_bytes",
            "history",
            env.token,
        ]:
            assert forbidden not in serialized
    for item in alerts:
        detail = fetch(env.auth.client, ALERTS + "/" + item["id"], kind=item["kind"])
        assert detail == item and item["evidence_confidence"] == "high"
        evidence = fetch(
            env.auth.client, ALERTS + "/" + item["id"] + "/evidence", kind=item["kind"]
        )
        assert evidence["total_matches"] == 1 and len(evidence["items"]) == 1
        assert fetch(
            env.auth.client, ALERTS + "/" + item["id"] + "/failure-snapshots", kind=item["kind"]
        ) == {"applicable": False, "items": [], "next_cursor": None}
        if item["kind"] == "network":
            fact = evidence["items"][0]["event"]
            assert item["device_id"] == str(device) and item["severity"] == "medium"
            assert fact["source_session_id"] == source["id"]
            assert fact["observed_at"] != fact["received_at"]
            assert fact["mapping_revision_id"] and fact["baseline_revision_id"]
            assert fact["clock_basis"] == "registered_fixture"
        else:
            assert "device_id" not in item and "responder_ip" not in item
            assert item["identity_confidence"] == "unknown" and item["severity"] == "low"
            assert item["episode"]["basis_sequence"] == "0"
            assert item["episode"]["recovery_at"] is None and item["time_basis"] == "server_time"
    for item in incidents:
        members = fetch(
            env.auth.client, INCIDENTS + "/" + item["id"] + "/alerts", kind=item["kind"]
        )
        assert len(members["items"]) == item["alert_count"]
        assert {a["kind"] for a in members["items"]} == {item["kind"]}
    if role == "viewer":
        assert env.auth.client.get("/api/v1/events").status_code == 403
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope) == audit_before_reads


def test_auth_tenant_typed_parents_and_absence_do_not_disclose_data(sensor_env):
    env = sensor_env
    prepare(env)
    paths = list(targets(env.auth.client))
    env.auth.client.cookies.clear()
    for path in paths:
        assert env.auth.client.get(path).status_code == 401
        assert env.auth.client.get(path, headers=bearer(env)).status_code == 401
    signin(env.auth, "foreign", tenant="lab-b")
    for path in paths:
        result = env.auth.client.get(path)
        if path in {ALERTS, INCIDENTS}:
            assert result.status_code == 200 and result.json()["items"] == []
        else:
            assert result.status_code == 404
    signin(env.auth)
    for root in [ALERTS, INCIDENTS]:
        item = fetch(env.auth.client, root)["items"][0]
        assert env.auth.client.get(root + "/" + item["id"]).status_code == 422
        opposite = "sensor" if item["kind"] == "network" else "network"
        assert (
            env.auth.client.get(root + "/" + item["id"], params={"kind": opposite}).status_code
            == 404
        )
        assert (
            env.auth.client.get(
                root + "/" + str(uuid4()), params={"kind": item["kind"]}
            ).status_code
            == 404
        )


def test_equal_uuid_and_time_in_separate_namespaces_paginate_exactly_once(sensor_env):
    env = sensor_env
    prepare(env, collide=True)
    with transaction(env.auth.engine) as session:
        for model in (NetworkAlert, NetworkIncident):
            session.execute(
                update(model).values(created_at=env.auth.clock(), updated_at=env.auth.clock())
            )
    for root in [ALERTS, INCIDENTS]:
        expected = fetch(env.auth.client, root)["items"]
        assert expected[0]["kind"] == "sensor"
        assert any(n["id"] == expected[0]["id"] and n["kind"] == "network" for n in expected)
        found, cursor = [], None
        for _ in range(5):
            page = fetch(env.auth.client, root, limit=1, **({"after": cursor} if cursor else {}))
            found.extend(page["items"])
            cursor = page["next_cursor"]
            if cursor is None:
                break
        assert found == expected and len({(i["kind"], i["id"]) for i in found}) == len(expected)
        for item in found:
            assert fetch(env.auth.client, root + "/" + item["id"], kind=item["kind"]) == item
            suffix = "/evidence" if root == ALERTS else "/alerts"
            nested = fetch(env.auth.client, root + "/" + item["id"] + suffix, kind=item["kind"])
            assert {entry["kind"] for entry in nested["items"]} == {item["kind"]}


@pytest.mark.parametrize("change", ["expiry", "deactivate", "logout"])
def test_every_investigation_read_rechecks_current_session_authority(sensor_env, change):
    from tests.integration.auth_support import mutation_headers

    env = sensor_env
    prepare(env)
    paths = list(targets(env.auth.client))
    info = signin(env.auth, "viewer")
    assert env.auth.client.get(ALERTS).status_code == 200
    if change == "expiry":
        env.auth.clock.now += timedelta(seconds=env.auth.settings.session_ttl_seconds)
    elif change == "deactivate":
        with transaction(env.auth.engine) as session:
            session.execute(
                update(User).where(User.id == env.auth.ids["viewer"]).values(active=False)
            )
    else:
        assert (
            env.auth.client.post("/api/v1/auth/logout", headers=mutation_headers(info)).status_code
            == 200
        )
    for path in paths:
        assert env.auth.client.get(path).status_code == 401


def test_filters_closed_half_open_and_cursors_bound_to_actor_purpose_filters_parent(sensor_env):
    env = sensor_env
    _, device = prepare(env)
    assert len(fetch(env.auth.client, ALERTS, device_id=str(device))["items"]) == 2
    assert len(fetch(env.auth.client, ALERTS, sensor_id=env.sensor["id"])["items"]) == 3
    assert len(fetch(env.auth.client, INCIDENTS, sensor_id=env.sensor["id"])["items"]) == 2
    for root in [ALERTS, INCIDENTS]:
        assert len(fetch(env.auth.client, root, rule_id="NET-001")["items"]) == 1
        assert len(fetch(env.auth.client, root, severity="low")["items"]) == 1
        assert fetch(env.auth.client, root, sensor_id=str(uuid4()))["items"] == []
        assert fetch(env.auth.client, root, device_id=str(uuid4()))["items"] == []
        assert (
            fetch(
                env.auth.client,
                root,
                created_from=(env.auth.clock() + timedelta(microseconds=1)).isoformat(),
            )["items"]
            == []
        )
        first = fetch(env.auth.client, root, limit=1)
        cursor = first["next_cursor"]
        assert cursor
        assert (
            len(fetch(env.auth.client, root, limit=100, after=cursor)["items"])
            == len(fetch(env.auth.client, root)["items"]) - 1
        )
        for changed in [{"after": cursor, "kind": "network"}, {"after": cursor + "x"}]:
            assert env.auth.client.get(root, params=changed).status_code == 422
        other = INCIDENTS if root == ALERTS else ALERTS
        assert env.auth.client.get(other, params={"after": cursor}).status_code == 422
        signin(env.auth, "viewer")
        assert env.auth.client.get(root, params={"after": cursor}).status_code == 422
        signin(env.auth)
    incident = fetch(env.auth.client, INCIDENTS, kind="network")["items"][0]
    path = INCIDENTS + "/" + incident["id"] + "/alerts"
    cursor = fetch(env.auth.client, path, kind="network", limit=1)["next_cursor"]
    assert cursor and len(fetch(env.auth.client, path, kind="network", after=cursor)["items"]) == 1
    assert (
        env.auth.client.get(
            INCIDENTS + "/" + str(uuid4()) + "/alerts", params={"kind": "network", "after": cursor}
        ).status_code
        == 404
    )
    network_alert = fetch(env.auth.client, ALERTS, kind="network")["items"][0]
    assert (
        env.auth.client.get(
            ALERTS + "/" + network_alert["id"] + "/evidence",
            params={"kind": "network", "after": cursor},
        ).status_code
        == 422
    )


def test_malformed_filters_and_duplicate_queries_have_safe_errors(sensor_env):
    env = sensor_env
    for root in [ALERTS, INCIDENTS]:
        for query in [
            {"limit": "0"},
            {"limit": "101"},
            {"limit": "1.0"},
            {"limit": "true"},
            {"kind": "manual-private-sentinel"},
            {"tenant_id": "private-sentinel"},
            {"after": "private-sentinel"},
            {"rule_id": "NET-999"},
            {"severity": "critical"},
            {"created_from": "2026-11-05T00:00:00"},
            {"created_from": "2026-11-05T00:00:00.1234567Z"},
            {"created_from": "0001-01-01T00:00:00+01:00"},
            {"created_until": "9999-12-31T23:59:59-01:00"},
            {"created_from": "2026-11-06T00:00:00Z", "created_until": "2026-11-05T00:00:00Z"},
            [("kind", "network"), ("kind", "sensor")],
        ]:
            result = env.auth.client.get(root, params=query)
            assert result.status_code == 422 and "private-sentinel" not in result.text


def test_sensor_recovery_preserves_human_disposition_assignment_version(sensor_env):
    env = sensor_env
    prepare(env)
    with transaction(env.auth.engine) as session:
        item = session.scalar(select(SensorGapIncident))
        item.status, item.version, item.assigned_user_id = (
            "under_review",
            7,
            env.auth.ids["analyst"],
        )
    before = fetch(env.auth.client, INCIDENTS, kind="sensor")["items"][0]
    env.auth.clock.now += timedelta(seconds=20)
    assert heartbeat(env).status_code == 200
    gap_drain(env)
    after = fetch(env.auth.client, INCIDENTS + "/" + before["id"], kind="sensor")
    for field in ["status", "version", "assigned_user_id", "resolution_reason", "resolved_at"]:
        assert after[field] == before[field]
    assert after["episode"]["recovery_sequence"] == "1" and after["episode"]["recovery_at"]
    assert after["time_basis"] == "server_time"


def test_net003_original_positive_snapshots_witnesses_and_cursor_pages(sensor_env):
    env = sensor_env
    source = window_prepare(env)
    accept(env, source, records("failures"))
    window_drain(env)
    item = fetch(env.auth.client, ALERTS, rule_id="NET-003")["items"][0]
    path = ALERTS + "/" + item["id"]
    snapshot_page = fetch(env.auth.client, path + "/failure-snapshots", kind="network")
    assert snapshot_page["applicable"] and snapshot_page["items"]
    for snap in snapshot_page["items"]:
        assert snap["qualifying_count"] >= 5 and snap["window_seconds"] == 60
        assert len({w["id"] for w in snap["witnesses"]}) == 5
        assert {w["source_session_id"] for w in snap["witnesses"]} == {source["id"]}
        assert {w["connection_state"] for w in snap["witnesses"]} <= {"S0", "REJ"}
    for suffix in ["/evidence", "/failure-snapshots"]:
        expected = fetch(env.auth.client, path + suffix, kind="network")["items"]
        found, cursor = [], None
        for _ in range(50):
            page = fetch(
                env.auth.client,
                path + suffix,
                kind="network",
                limit=1,
                **({"after": cursor} if cursor else {}),
            )
            found.extend(page["items"])
            cursor = page["next_cursor"]
            if not cursor:
                break
        assert found == expected
    with transaction(env.auth.engine) as session:
        witness = session.scalar(select(FailureWindowWitness))
        session.delete(witness)
    result = env.auth.client.get(path + "/failure-snapshots", params={"kind": "network"})
    assert result.status_code == 503 and result.json()["error"]["code"] == "evidence_unavailable"


@pytest.mark.parametrize("corruption", ["match", "membership", "rule"])
def test_missing_positive_evidence_or_catalog_fails_closed(sensor_env, corruption):
    env = sensor_env
    prepare(env)
    alert = fetch(env.auth.client, ALERTS, kind="network")["items"][0]
    incident = fetch(env.auth.client, INCIDENTS, kind="network")["items"][0]
    with transaction(env.auth.engine) as session:
        if corruption == "match":
            session.execute(delete(AlertMatch).where(AlertMatch.alert_id == UUID(alert["id"])))
            path = ALERTS + "/" + alert["id"] + "/evidence"
        elif corruption == "membership":
            session.execute(
                delete(IncidentAlert).where(IncidentAlert.incident_id == UUID(incident["id"]))
            )
            path = INCIDENTS + "/" + incident["id"] + "/alerts"
        else:
            session.execute(
                update(RuleDefinition)
                .where(RuleDefinition.rule_id == alert["rule_id"])
                .values(spec_json="{}")
            )
            path = ALERTS + "/" + alert["id"]
    result = env.auth.client.get(path, params={"kind": "network"})
    assert result.status_code == 503 and result.json()["error"]["code"] == "evidence_unavailable"


def test_index_upgrade_preserves_existing_investigation_rows_and_audit(sensor_env):
    env = sensor_env
    prepare(env)
    before = {path: fetch(env.auth.client, path) for path in targets(env.auth.client)}
    with transaction(env.auth.engine) as session:
        audit = verify_chain(session, env.auth.scope)
    with env.auth.engine.begin() as connection:
        revision_step(connection, "0015_investigation_reads", "downgrade")
        assert "ix_gap_alerts_tenant_time" not in {
            i["name"] for i in inspect(connection).get_indexes("sensor_gap_alerts")
        }
        revision_step(connection, "0015_investigation_reads", "upgrade")
        command.check(migration_config(connection))
    assert {path: fetch(env.auth.client, path) for path in before} == before
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope) == audit


def test_shared_approved_read_budget_and_deadline_reset(sensor_env):
    env = sensor_env
    for index in range(120):
        assert env.auth.client.get(ALERTS if index % 2 else INCIDENTS).status_code == 200
    result = env.auth.client.get(ALERTS)
    assert result.status_code == 429 and int(result.headers["retry-after"]) > 0
    env.auth.clock.now += timedelta(seconds=61)
    with env.auth.engine.connect() as connection:
        original = connection.scalar(text("SHOW statement_timeout"))

    def slow(connection, cursor, statement, parameters, context, executemany):
        return (
            ("SELECT pg_sleep(10)", ())
            if "FROM network_alerts" in statement
            else (statement, parameters)
        )

    event.listen(env.auth.engine, "before_cursor_execute", slow, retval=True)
    try:
        response = env.auth.client.get(ALERTS)
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", slow)
    assert response.status_code == 503 and "pg_sleep" not in response.text
    assert env.auth.client.get(ALERTS).status_code == 200
    with env.auth.engine.connect() as connection:
        assert connection.scalar(text("SHOW statement_timeout")) == original


@pytest.mark.parametrize(
    "corruption",
    ["witness_port", "witness_policy", "anchor_policy", "match_policy", "match_identity"],
)
def test_positive_evidence_rejects_contradictory_original_predicate(sensor_env, corruption):
    env = sensor_env
    source = window_prepare(env)
    accept(env, source, records("failures"))
    window_drain(env)
    alert = fetch(env.auth.client, ALERTS, rule_id="NET-003")["items"][0]
    path = ALERTS + "/" + alert["id"]
    snapshots = fetch(env.auth.client, path + "/failure-snapshots", kind="network")["items"]
    snapshot = snapshots[0]
    anchor = UUID(snapshot["anchor"]["id"])
    anchors = {UUID(item["anchor"]["id"]) for item in snapshots}
    with transaction(env.auth.engine) as session:
        witness = session.scalar(
            select(FailureWindowWitness).where(
                FailureWindowWitness.tenant_id == env.auth.scope.tenant_id,
                FailureWindowWitness.snapshot_id == UUID(snapshot["id"]),
                FailureWindowWitness.event_id.not_in(anchors),
            )
        )
        assert witness is not None
        target = witness.event_id if corruption.startswith("witness") else anchor
        if corruption == "witness_port":
            change = {"responder_port": 444}
        elif corruption == "match_identity":
            change = {"identity_confidence": "medium"}
        else:
            change = {"baseline_reason": "expired"}
        session.execute(
            update(NetworkEvent)
            .where(
                NetworkEvent.tenant_id == env.auth.scope.tenant_id,
                NetworkEvent.id == target,
            )
            .values(**change)
        )
    suffix = "/evidence" if corruption.startswith("match") else "/failure-snapshots"
    response = env.auth.client.get(path + suffix, params={"kind": "network"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "evidence_unavailable"
    assert response.headers["cache-control"] == "no-store"
    for forbidden in ["NetworkEvent", "baseline_reason", str(target), env.token]:
        assert forbidden not in response.text


def test_current_policy_retirement_keeps_original_positive_snapshot_readable(sensor_env):
    env = sensor_env
    source = window_prepare(env)
    accept(env, source, records("failures"))
    window_drain(env)
    alert = fetch(env.auth.client, ALERTS, rule_id="NET-003")["items"][0]
    path = ALERTS + "/" + alert["id"]
    before = {
        suffix: fetch(env.auth.client, path + suffix, kind="network")
        for suffix in ["/evidence", "/failure-snapshots"]
    }
    fact = before["/evidence"]["items"][0]["event"]
    with transaction(env.auth.engine) as session:
        baseline = session.scalar(
            select(Baseline).where(
                Baseline.tenant_id == env.auth.scope.tenant_id,
                Baseline.id == UUID(fact["baseline_id"]),
            )
        )
        assert baseline is not None
        publish_baseline(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            baseline.device_id,
            baseline.capture_segment_id,
            BaselinePublish(
                expected_version=baseline.version,
                state="retired",
                peers=[],
                services=[],
                rationale="Current synthetic policy retirement after captured evidence",
            ),
            env.auth.clock(),
            uuid4(),
        )
    for suffix, original in before.items():
        assert fetch(env.auth.client, path + suffix, kind="network") == original


@pytest.mark.parametrize("suffix", ["/evidence", "/failure-snapshots"])
def test_selected_net003_successful_state_is_not_positive_failure_evidence(sensor_env, suffix):
    env = sensor_env
    source = window_prepare(env)
    accept(env, source, records("failures"))
    window_drain(env)
    alert = fetch(env.auth.client, ALERTS, rule_id="NET-003")["items"][0]
    path = ALERTS + "/" + alert["id"]
    anchor = fetch(env.auth.client, path + "/evidence", kind="network")["items"][0]["event"]
    with transaction(env.auth.engine) as session:
        session.execute(
            update(NetworkEvent)
            .where(
                NetworkEvent.tenant_id == env.auth.scope.tenant_id,
                NetworkEvent.id == UUID(anchor["id"]),
            )
            .values(connection_state="SF")
        )
    response = env.auth.client.get(path + suffix, params={"kind": "network"})
    assert response.status_code == 503
    assert set(response.json()) == {"error", "request_id"}
    assert response.json()["error"] == {
        "code": "evidence_unavailable",
        "message": "Investigation evidence is incomplete",
    }


@pytest.mark.parametrize("rule_id", ["NET-001", "NET-002", "NET-003"])
def test_selected_match_reason_agrees_with_its_verified_original_rule(sensor_env, rule_id):
    env = sensor_env
    if rule_id == "NET-003":
        source = window_prepare(env)
        accept(env, source, records("failures"))
        window_drain(env)
    else:
        network_prepare(env)
        network_drain(env)
    alert = fetch(env.auth.client, ALERTS, rule_id=rule_id)["items"][0]
    path = ALERTS + "/" + alert["id"] + "/evidence"
    evaluation = fetch(env.auth.client, path, kind="network")["items"][0]["evaluation_id"]
    wrong_reason = {
        "NET-001": "port_transport_not_approved",
        "NET-002": "failure_threshold",
        "NET-003": "peer_not_approved",
    }[rule_id]
    with transaction(env.auth.engine) as session:
        session.execute(
            update(RuleEvaluation)
            .where(
                RuleEvaluation.tenant_id == env.auth.scope.tenant_id,
                RuleEvaluation.id == UUID(evaluation),
            )
            .values(reason=wrong_reason)
        )
    response = env.auth.client.get(path, params={"kind": "network"})
    assert response.status_code == 503
    assert set(response.json()) == {"error", "request_id"}
    assert response.json()["error"] == {
        "code": "evidence_unavailable",
        "message": "Investigation evidence is incomplete",
    }


def test_selected_net003_non_tcp_tuple_is_not_positive_failure_evidence(sensor_env):
    env = sensor_env
    source = window_prepare(env)
    accept(env, source, records("failures"))
    window_drain(env)
    alert = fetch(env.auth.client, ALERTS, rule_id="NET-003")["items"][0]
    path = ALERTS + "/" + alert["id"] + "/evidence"
    selected = fetch(env.auth.client, path, kind="network")
    assert len(selected["items"]) == selected["total_matches"]
    events = [UUID(item["event"]["id"]) for item in selected["items"]]
    with transaction(env.auth.engine) as session:
        session.execute(
            update(NetworkAlert)
            .where(
                NetworkAlert.tenant_id == env.auth.scope.tenant_id,
                NetworkAlert.id == UUID(alert["id"]),
            )
            .values(transport="udp")
        )
        session.execute(
            update(NetworkEvent)
            .where(
                NetworkEvent.tenant_id == env.auth.scope.tenant_id,
                NetworkEvent.id.in_(events),
            )
            .values(transport="udp")
        )
    response = env.auth.client.get(path, params={"kind": "network"})
    assert response.status_code == 503
    assert set(response.json()) == {"error", "request_id"}
    assert response.json()["error"] == {
        "code": "evidence_unavailable",
        "message": "Investigation evidence is incomplete",
    }


def test_original_snapshot_anchor_validates_persisted_reason_outside_match_page(sensor_env):
    env = sensor_env
    source = window_prepare(env)
    accept(env, source, records("failures"))
    window_drain(env)
    alert = fetch(env.auth.client, ALERTS, rule_id="NET-003")["items"][0]
    path = ALERTS + "/" + alert["id"]
    match = fetch(env.auth.client, path + "/evidence", kind="network", limit=1)
    snapshots = fetch(env.auth.client, path + "/failure-snapshots", kind="network", limit=3)
    represented = {item["evaluation_id"] for item in match["items"]}
    anchor = next(item for item in snapshots["items"] if item["evaluation_id"] not in represented)
    with transaction(env.auth.engine) as session:
        session.execute(
            update(RuleEvaluation)
            .where(
                RuleEvaluation.tenant_id == env.auth.scope.tenant_id,
                RuleEvaluation.id == UUID(anchor["evaluation_id"]),
            )
            .values(reason="peer_not_approved")
        )
    assert fetch(env.auth.client, path + "/evidence", kind="network", limit=1) == match
    response = env.auth.client.get(
        path + "/failure-snapshots", params={"kind": "network", "limit": 3}
    )
    assert response.status_code == 503
    assert set(response.json()) == {"error", "request_id"}
    assert response.json()["error"] == {
        "code": "evidence_unavailable",
        "message": "Investigation evidence is incomplete",
    }
    for forbidden in ["peer_not_approved", "RuleEvaluation", anchor["evaluation_id"], env.token]:
        assert forbidden not in response.text


@pytest.mark.parametrize(
    "corruption", ["anchor_admission", "witness_admission", "missing_admission", "count_five"]
)
def test_original_snapshot_requires_eligible_admissions_and_five_anchor(sensor_env, corruption):
    from mediguard_api.detection.temporal_models import FailureWindowSnapshot, WindowAdmission

    env = sensor_env
    source = window_prepare(env)
    accept(env, source, records("failures"))
    window_drain(env)
    alert = fetch(env.auth.client, ALERTS, rule_id="NET-003")["items"][0]
    path = ALERTS + "/" + alert["id"] + "/failure-snapshots"
    snapshots = fetch(env.auth.client, path, kind="network", limit=3)["items"]
    snapshot = next(item for item in snapshots if item["qualifying_count"] == 6)
    assert snapshot["anchor"]["id"] not in {item["id"] for item in snapshot["witnesses"]}
    anchor_ids = {item["anchor"]["id"] for item in snapshots}
    target = (
        snapshot["anchor"]["id"]
        if corruption == "anchor_admission"
        else next(item["id"] for item in snapshot["witnesses"] if item["id"] not in anchor_ids)
    )
    with transaction(env.auth.engine) as session:
        if corruption == "count_five":
            session.execute(
                update(FailureWindowSnapshot)
                .where(
                    FailureWindowSnapshot.tenant_id == env.auth.scope.tenant_id,
                    FailureWindowSnapshot.id == UUID(snapshot["id"]),
                )
                .values(qualifying_count=5)
            )
        elif corruption == "missing_admission":
            session.execute(
                delete(WindowAdmission).where(
                    WindowAdmission.tenant_id == env.auth.scope.tenant_id,
                    WindowAdmission.event_id == UUID(target),
                )
            )
        else:
            session.execute(
                update(WindowAdmission)
                .where(
                    WindowAdmission.tenant_id == env.auth.scope.tenant_id,
                    WindowAdmission.event_id == UUID(target),
                )
                .values(status="late_excluded")
            )
    response = env.auth.client.get(path, params={"kind": "network", "limit": 3})
    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "evidence_unavailable",
        "message": "Investigation evidence is incomplete",
    }
    assert target not in response.text


def test_selected_net003_match_requires_original_eligible_admission(sensor_env):
    from mediguard_api.detection.temporal_models import WindowAdmission

    env = sensor_env
    source = window_prepare(env)
    accept(env, source, records("failures"))
    window_drain(env)
    alert = fetch(env.auth.client, ALERTS, rule_id="NET-003")["items"][0]
    path = ALERTS + "/" + alert["id"] + "/evidence"
    fact = fetch(env.auth.client, path, kind="network")["items"][0]["event"]
    with transaction(env.auth.engine) as session:
        session.execute(
            update(WindowAdmission)
            .where(
                WindowAdmission.tenant_id == env.auth.scope.tenant_id,
                WindowAdmission.event_id == UUID(fact["id"]),
            )
            .values(status="late_excluded")
        )
    result = env.auth.client.get(path, params={"kind": "network"})
    assert result.status_code == 503
    assert result.json()["error"] == {
        "code": "evidence_unavailable",
        "message": "Investigation evidence is incomplete",
    }
