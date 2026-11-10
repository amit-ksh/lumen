import base64
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from mediguard_api import pagination
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.detection.models import IncidentAlert
from mediguard_api.inventory.schemas import MappingCreate
from mediguard_api.inventory.service import create_mapping
from mediguard_contracts.fixture_catalog import approved_fixtures
from sqlalchemy import delete, event, inspect, text

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.sensor_support import SensorEnvironment, bearer, sensor_body
from tests.integration.test_event_reads import prepare as prepare_events
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_failure_windows import records
from tests.integration.test_ingestion import body, send, source_time
from tests.integration.test_investigation_reads import ALERTS, INCIDENTS, fetch, prepare
from tests.integration.test_investigation_workflow import create, write
from tests.integration.test_sensor_gaps import heartbeat
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres
SUMMARY = "/api/v1/dashboard/summary"


def seed_peers(env):
    """Actual synthetic ingestion, including distinct real endpoint group keys."""
    descriptor = next(f for f in approved_fixtures() if f.fixture_id == "metadata-v1-peer-edges")
    registered = register(
        env,
        fixture_id=descriptor.fixture_id,
        manifest_sha256=descriptor.manifest_sha256,
        content_sha256=descriptor.content_sha256,
    )
    assert registered.status_code == 200, registered.text
    source = registered.json()["source"]
    devices, _ = configuration(env, source)
    rows = records("peer-edges")
    for batch in (rows[:3], rows[3:]):
        result = send(env, body(source, records=batch))
        assert result.status_code == 200, result.text
        assert result.json()["accepted_count"] == len(batch), result.text
        env.auth.clock.now += timedelta(seconds=1)
    return source, str(devices[0])


def test_empty_summary_has_exact_zero_counts_and_unknown_times(auth_env):
    signin(auth_env)
    value = fetch(auth_env.client, SUMMARY)
    assert value["scope"] == "retained_synthetic_metadata"
    assert value["coverage_status"] == "unverified"
    assert value["inventory"] == {"registered": "0", "active": "0", "archived": "0"}
    assert value["sensors"] == {
        "registered": "0",
        "recent_contact": "0",
        "stale_contact": "0",
        "unknown_contact": "0",
        "clock_uncertain": "0",
        "latest_received_at": None,
    }
    assert (
        value["alerts"]["total"]
        == value["incidents"]["total"]
        == value["events"]["retained"]
        == "0"
    )
    assert value["events"]["latest_observed_at"] is None
    assert value["events"]["latest_received_at"] is None
    assert value["alerts"]["latest_created_at"] is None


@pytest.mark.parametrize("role", ["admin", "analyst", "viewer"])
def test_all_roles_read_selected_actual_observed_groups_without_raw_escalation(sensor_env, role):
    env = sensor_env
    source, _ = prepare_events(env, mapped=1)
    signin(env.auth, role)
    summary = fetch(env.auth.client, SUMMARY)
    assert summary["events"]["retained"] == summary["events"]["resolved_identity"] == "1"
    assert summary["sensors"]["registered"] == "1"
    events = env.auth.client.get("/api/v1/events").json()["items"] if role != "viewer" else None
    if events is None:
        signin(env.auth, "admin")
        events = fetch(env.auth.client, "/api/v1/events")["items"]
        signin(env.auth, role)
    device = events[0]["device_id"]
    peers = fetch(env.auth.client, "/api/v1/devices/" + device + "/peers")
    assert peers["device_id"] == device and peers["scope"] == "retained_records"
    assert peers["next_cursor"] is None and len(peers["items"]) == 1
    peer = peers["items"][0]
    assert peer["capture_segment_id"] == env.segment["id"]
    assert peer["event_count"] == "1"
    assert peer["identity_confidence_counts"] == {
        "high": "1",
        "medium": "0",
        "low": "0",
        "unknown": "0",
    }
    assert peer["first_observed_at"] == peer["last_observed_at"] == source["synthetic_start_at"]
    assert peer["first_received_at"] != peer["first_observed_at"]
    assert peer["service"] is None and peer["source_type"] == "fixture"
    for forbidden in (
        "tenant_id",
        "origin_bytes",
        "event_fingerprint",
        "accepted_credential_id",
        env.token,
    ):
        assert forbidden not in str(peers)
    if role == "viewer":
        assert env.auth.client.get("/api/v1/events").status_code == 403
    assert env.auth.client.get("/api/v1/devices/" + str(uuid4()) + "/peers").status_code == 404


def test_contact_totals_match_registry_at_exact_boundaries_rotation_and_revocation(sensor_env):
    env = sensor_env
    start = env.auth.clock()
    path = "/api/v1/sensors/" + env.sensor["id"]

    def compare(state, uncertain=False):
        sensor = fetch(env.auth.client, path)
        totals = fetch(env.auth.client, SUMMARY)["sensors"]
        assert sensor["health"]["state"] == state
        assert totals == {
            "registered": "1",
            "recent_contact": str(int(state == "recent")),
            "stale_contact": str(int(state == "stale")),
            "unknown_contact": str(int(state == "unknown")),
            "clock_uncertain": str(int(uncertain)),
            "latest_received_at": sensor["last_seen_at"],
        }

    for delta, state, uncertain in [
        (timedelta(0), "unknown", False),
        (timedelta(seconds=180), "unknown", False),
        (timedelta(seconds=180, microseconds=1), "stale", False),
        (timedelta(seconds=-1), "unknown", True),
    ]:
        env.auth.clock.now = start + delta
        compare(state, uncertain)
    env.auth.clock.now = start
    assert heartbeat(env).status_code == 200
    for delta, state in [
        (timedelta(0), "recent"),
        (timedelta(seconds=180), "recent"),
        (timedelta(seconds=180, microseconds=1), "stale"),
    ]:
        env.auth.clock.now = start + delta
        compare(state)
    env.auth.clock.now = start + timedelta(seconds=200)
    rotated = env.auth.client.post(
        path + "/rotate-token",
        headers=mutation_headers(env.info),
        json={"version": 1, "rationale": "Synthetic contact clock boundary"},
    )
    assert rotated.status_code == 200, rotated.text
    env.auth.clock.now = start + timedelta(seconds=199)
    compare("unknown", True)
    env.auth.clock.now = start + timedelta(seconds=200)
    revoked = env.auth.client.post(
        path + "/revoke-token",
        headers=mutation_headers(env.info),
        json={"version": 2, "rationale": "Synthetic independent credential state"},
    )
    assert revoked.status_code == 200, revoked.text
    compare("stale")


def test_real_endpoint_grouping_paging_port_drilldown_and_archive_history(sensor_env):
    env = sensor_env
    source, device = seed_peers(env)
    path = "/api/v1/devices/" + device + "/peers"
    result = fetch(env.auth.client, path)
    expected = result["items"]
    assert [
        (item["responder_ip"], item["responder_port"], item["transport"], item["event_count"])
        for item in expected
    ] == [
        ("198.51.100.20", 0, "tcp", "2"),
        ("198.51.100.20", 65535, "tcp", "1"),
        ("198.51.100.21", 443, "tcp", "1"),
        ("2001:db8::20", 443, "udp", "1"),
    ]
    assert expected[0]["first_received_at"] < expected[0]["last_received_at"]
    assert all(item["skew_suspected_count"] == item["event_count"] for item in expected)
    found, cursor = [], None
    for _ in range(5):
        page = fetch(env.auth.client, path, limit=1, **({"after": cursor} if cursor else {}))
        found.extend(page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert found == expected and cursor is None
    for item in expected:
        details = fetch(
            env.auth.client,
            "/api/v1/events",
            device_id=device,
            capture_segment_id=item["capture_segment_id"],
            responder_ip=item["responder_ip"],
            responder_port=item["responder_port"],
            transport=item["transport"],
        )["items"]
        assert len(details) == int(item["event_count"])
    for port in (0, 65535):
        selected = fetch(env.auth.client, "/api/v1/events", origin_port=port)["items"]
        assert len(selected) == 1 and selected[0]["origin_port"] == port
    assert fetch(env.auth.client, path, observed_until=source["synthetic_start_at"])["items"] == []
    assert (
        fetch(env.auth.client, path, observed_from=source["synthetic_start_at"])["items"]
        == expected
    )
    archived = env.auth.client.post(
        "/api/v1/devices/" + device + "/archive",
        headers=mutation_headers(env.info),
        json={"version": 1, "rationale": "Synthetic inventory lifecycle preserves attribution"},
    )
    assert archived.status_code == 200, archived.text
    assert fetch(env.auth.client, path) == result
    assert fetch(env.auth.client, SUMMARY)["inventory"] == {
        "registered": "1",
        "active": "0",
        "archived": "1",
    }


def test_peer_cursors_bind_endpoint_parent_filters_actor_and_tenant(sensor_env):
    env = sensor_env
    _, device = seed_peers(env)
    path = "/api/v1/devices/" + device + "/peers"
    first = fetch(env.auth.client, path, limit=1)
    cursor = first["next_cursor"]
    assert cursor
    assert len(fetch(env.auth.client, path, limit=100, after=cursor)["items"]) == 3
    for change in [
        {"capture_segment_id": env.segment["id"]},
        {"observed_from": "2026-11-05T00:00:00Z"},
        {"after": ("A" if cursor[0] != "A" else "B") + cursor[1:]},
    ]:
        assert env.auth.client.get(path, params={"after": cursor, **change}).status_code == 422
    other = env.auth.client.post(
        "/api/v1/devices",
        headers=mutation_headers(env.info),
        json={
            "asset_tag": "SYN-OTHER",
            "name": "Synthetic unobserved device",
            "profile": "patient_monitor",
        },
    )
    assert other.status_code == 201, other.text
    other_path = "/api/v1/devices/" + other.json()["id"] + "/peers"
    assert fetch(env.auth.client, other_path)["items"] == []
    assert env.auth.client.get(other_path, params={"after": cursor}).status_code == 422
    signin(env.auth, "viewer")
    assert env.auth.client.get(path, params={"after": cursor}).status_code == 422
    signin(env.auth, "foreign", tenant="lab-b")
    assert env.auth.client.get(path, params={"after": cursor}).status_code == 404
    assert fetch(env.auth.client, SUMMARY)["events"]["retained"] == "0"
    env.auth.client.cookies.clear()
    for target in (path, SUMMARY):
        assert env.auth.client.get(target).status_code == 401
        assert env.auth.client.get(target, headers=bearer(env)).status_code == 401


def test_real_typed_reverse_memberships_and_human_summary_partitions(sensor_env):
    env = sensor_env
    prepare(env, collide=True)
    alerts = fetch(env.auth.client, ALERTS)["items"]
    network = next(a for a in alerts if a["kind"] == "network")
    sensor = next(a for a in alerts if a["kind"] == "sensor")
    assert network["id"] == sensor["id"] or any(
        a["kind"] == "network" and a["id"] == sensor["id"] for a in alerts
    )
    cases = [create(env, env.info)["incident_id"] for _ in range(3)]
    for identifier, linked in [(cases[0], [network, sensor]), (cases[1], [network])]:
        version = 1
        for alert in linked:
            result = write(
                env,
                env.info,
                INCIDENTS + "/" + identifier + "/alerts",
                {
                    "operation_id": str(uuid4()),
                    "expected_version": version,
                    "rationale": "Synthetic explicit human correlation",
                    "alert_kind": alert["kind"],
                    "alert_id": alert["id"],
                },
                kind="manual",
            )
            assert result.status_code == 200, result.text
            version += 1
    for identifier, status in [(cases[0], "under_review"), (cases[1], "resolved")]:
        detail = fetch(env.auth.client, INCIDENTS + "/" + identifier, kind="manual")
        result = write(
            env,
            env.info,
            INCIDENTS + "/" + identifier + "/status",
            {
                "operation_id": str(uuid4()),
                "expected_version": detail["version"],
                "rationale": "Synthetic human disposition",
                "status": status,
            },
            method="PATCH",
            kind="manual",
        )
        assert result.status_code == 200, result.text
    assigned = write(
        env,
        env.info,
        INCIDENTS + "/" + cases[2] + "/assignment",
        {
            "operation_id": str(uuid4()),
            "expected_version": 1,
            "rationale": "Synthetic responsible analyst",
            "assigned_user_id": str(env.auth.ids["analyst"]),
        },
        method="PATCH",
        kind="manual",
    )
    assert assigned.status_code == 200, assigned.text
    expected_incidents = fetch(env.auth.client, INCIDENTS)["items"]
    for role in ("admin", "analyst", "viewer"):
        signin(env.auth, role)
        with transaction(env.auth.engine) as session:
            before = verify_chain(session, env.auth.scope)
        summary = fetch(env.auth.client, SUMMARY)
        assert summary["alerts"]["total"] == "3"
        assert (
            summary["alerts"]["network"],
            summary["alerts"]["sensor"],
            summary["alerts"]["low"],
            summary["alerts"]["medium"],
        ) == ("2", "1", "1", "2")
        assert {
            k: summary["incidents"][k]
            for k in (
                "total",
                "network",
                "sensor",
                "manual",
                "open",
                "under_review",
                "resolved",
                "unassigned",
            )
        } == dict(
            zip(
                (
                    "total",
                    "network",
                    "sensor",
                    "manual",
                    "open",
                    "under_review",
                    "resolved",
                    "unassigned",
                ),
                ("5", "1", "1", "3", "3", "1", "1", "4"),
                strict=True,
            )
        )
        for alert, manual_ids in [(network, cases[:2]), (sensor, cases[:1])]:
            path = ALERTS + "/" + alert["id"] + "/incidents"
            expected = [
                item
                for item in expected_incidents
                if (
                    item["kind"] == alert["kind"]
                    or item["kind"] == "manual"
                    and item["id"] in manual_ids
                )
            ]
            found, cursor = [], None
            for _ in range(5):
                page = fetch(
                    env.auth.client,
                    path,
                    kind=alert["kind"],
                    limit=1,
                    **({"after": cursor} if cursor else {}),
                )
                found.extend(page["items"])
                cursor = page["next_cursor"]
                if cursor is None:
                    break
            assert found == expected and cursor is None
        with transaction(env.auth.engine) as session:
            assert verify_chain(session, env.auth.scope) == before
    signin(env.auth, "foreign", tenant="lab-b")
    assert fetch(env.auth.client, SUMMARY)["incidents"]["total"] == "0"
    for alert in (network, sensor):
        assert (
            env.auth.client.get(
                ALERTS + "/" + alert["id"] + "/incidents", params={"kind": alert["kind"]}
            ).status_code
            == 404
        )
    env.auth.client.cookies.clear()
    for alert in (network, sensor):
        path = ALERTS + "/" + alert["id"] + "/incidents"
        assert env.auth.client.get(path, params={"kind": alert["kind"]}).status_code == 401
        assert (
            env.auth.client.get(
                path, params={"kind": alert["kind"]}, headers=bearer(env)
            ).status_code
            == 401
        )


@pytest.mark.parametrize("root", ["summary", "peers", "related"])
def test_selected_reads_are_closed_bounded_and_rate_limited(sensor_env, root):
    env = sensor_env
    if root == "summary":
        path, query = SUMMARY, {}
        invalid = [{"limit": 1}, {"tenant_id": str(env.auth.scope.tenant_id)}]
    elif root == "peers":
        _, device = seed_peers(env)
        path, query = "/api/v1/devices/" + device + "/peers", {}
        invalid = [
            {"limit": 0},
            {"limit": 101},
            {"limit": "1.0"},
            {"observed_from": "2026-11-05T00:00:00"},
            {"observed_from": "2026-11-05T00:00:00.1234567Z"},
            {"observed_from": "2026-11-06T00:00:00Z", "observed_until": "2026-11-05T00:00:00Z"},
            {"tenant_id": str(env.auth.scope.tenant_id)},
            {"capture_segment_id": str(uuid4())},
        ]
    else:
        prepare(env)
        alert = fetch(env.auth.client, ALERTS)["items"][0]
        path = ALERTS + "/" + alert["id"] + "/incidents"
        query = {"kind": alert["kind"]}
        invalid = [{"limit": 0}, {"limit": 101}, {"kind": "manual"}, {"private": "unsafe"}]
        assert env.auth.client.get(path).status_code == 422
    for bad in invalid:
        result = env.auth.client.get(path, params={**query, **bad})
        assert result.status_code == (404 if "capture_segment_id" in bad else 422), result.text
        assert "unsafe" not in result.text
    repeated = list(query.items()) + [("limit", "1"), ("limit", "2")]
    assert env.auth.client.get(path, params=repeated).status_code == 422
    # Use the same selected-read budget as the existing evidence endpoints.
    responses = [env.auth.client.get(path, params=query) for _ in range(125)]
    assert any(result.status_code == 429 for result in responses)
    assert all(result.status_code in {200, 429} for result in responses)
    assert env.auth.client.get("/health/live").status_code == 200


@pytest.mark.parametrize("root", ["summary", "peers", "related"])
def test_selected_read_deadlines_fail_safely_and_rollback_settings(sensor_env, root):
    env = sensor_env
    _, device = prepare(env)
    alert = fetch(env.auth.client, ALERTS)["items"][0]
    path, query, marker = {
        "summary": (SUMMARY, {}, "FROM devices"),
        "peers": ("/api/v1/devices/" + str(device) + "/peers", {}, "FROM network_events"),
        "related": (
            ALERTS + "/" + alert["id"] + "/incidents",
            {"kind": alert["kind"]},
            "FROM sensor_gap_incidents" if alert["kind"] == "sensor" else "FROM network_incidents",
        ),
    }[root]
    with env.auth.engine.connect() as connection:
        original = connection.scalar(text("SELECT current_setting('statement_timeout')"))

    def slow(connection, cursor, statement, parameters, context, executemany):
        return ("SELECT pg_sleep(10)", ()) if marker in statement else (statement, parameters)

    event.listen(env.auth.engine, "before_cursor_execute", slow, retval=True)
    try:
        result = env.auth.client.get(path, params=query)
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", slow)
    assert result.status_code == 503, result.text
    for forbidden in ("pg_sleep", "statement_timeout", "tenant_id", "SELECT"):
        assert forbidden not in result.text
    assert env.auth.client.get(path, params=query).status_code == 200
    with env.auth.engine.connect() as connection:
        assert connection.scalar(text("SELECT current_setting('statement_timeout')")) == original


def test_missing_automatic_link_is_unavailable_and_reverse_index_upgrade_preserves_rows(sensor_env):
    env = sensor_env
    prepare(env)
    alert = next(a for a in fetch(env.auth.client, ALERTS)["items"] if a["kind"] == "network")
    path = ALERTS + "/" + alert["id"] + "/incidents"
    original = fetch(env.auth.client, path, kind="network")
    with transaction(env.auth.engine) as session:
        before = verify_chain(session, env.auth.scope)
    with env.auth.engine.begin() as connection:
        config = migration_config(connection)
        command.downgrade(config, "0016_investigation_workflow")
        assert "ix_manual_alert_reverse" not in {
            i["name"] for i in inspect(connection).get_indexes("manual_incident_alerts")
        }
        command.upgrade(config, "head")
        command.check(config)
        assert "ix_manual_alert_reverse" in {
            i["name"] for i in inspect(connection).get_indexes("manual_incident_alerts")
        }
    assert fetch(env.auth.client, path, kind="network") == original
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope) == before
        session.execute(
            delete(IncidentAlert).where(
                IncidentAlert.tenant_id == env.auth.scope.tenant_id,
                IncidentAlert.alert_id == UUID(alert["id"]),
            )
        )
    unavailable = env.auth.client.get(path, params={"kind": "network"})
    assert unavailable.status_code == 503
    assert alert["id"] not in unavailable.text


@pytest.mark.parametrize("change", ["role", "expiry"])
def test_selected_reads_recheck_current_session_authority(sensor_env, change):
    env = sensor_env
    _, device = prepare(env)
    alert = fetch(env.auth.client, ALERTS)["items"][0]
    paths = [
        SUMMARY,
        "/api/v1/devices/" + str(device) + "/peers",
        ALERTS + "/" + alert["id"] + "/incidents?kind=" + alert["kind"],
    ]
    with TestClient(env.auth.app) as client:
        signin(env.auth, "analyst", client=client)
        for path in paths:
            assert client.get(path).status_code == 200
        if change == "role":
            result = env.auth.client.patch(
                "/api/v1/users/" + str(env.auth.ids["analyst"]),
                headers=mutation_headers(env.info),
                json={"version": 1, "role": "viewer"},
            )
            assert result.status_code == 200
        else:
            env.auth.clock.now += timedelta(seconds=env.auth.settings.session_ttl_seconds)
        for path in paths:
            result = client.get(path)
            assert result.status_code == 401
            assert alert["id"] not in result.text and str(device) not in result.text


@pytest.mark.parametrize("mapped,identity", [(0, "unknown"), (2, "ambiguous")])
def test_summary_preserves_unknown_and_ambiguous_original_attribution(sensor_env, mapped, identity):
    env = sensor_env
    source, _ = prepare_events(env, mapped=mapped)
    totals = fetch(env.auth.client, SUMMARY)["events"]
    assert totals == {
        "retained": "1",
        "resolved_identity": "0",
        "unknown_identity": str(int(identity == "unknown")),
        "ambiguous_identity": str(int(identity == "ambiguous")),
        "skew_suspected": "1",
        "latest_observed_at": source["synthetic_start_at"],
        "latest_received_at": env.auth.clock().isoformat().replace("+00:00", "Z"),
    }
    for device in fetch(env.auth.client, "/api/v1/devices")["items"]:
        assert fetch(env.auth.client, "/api/v1/devices/" + device["id"] + "/peers")["items"] == []


def test_old_event_cursor_is_accepted_and_new_port_contexts_cannot_be_dropped(sensor_env):
    env = sensor_env
    seed_peers(env)
    original = fetch(env.auth.client, "/api/v1/events")["items"]
    first = original[0]
    # Construct the old protocol independently of the refactored cursor models.
    filters = (
        '{"device_id":null,"sensor_id":null,"capture_segment_id":null,'
        '"source_session_id":null,"origin_ip":null,"responder_ip":null,'
        '"transport":null,"identity_status":null,"time_quality":null,'
        '"observed_from":null,"observed_until":null}'
    )
    proofs = env.auth.app.state.auth.proofs
    context = pagination.binding(
        proofs, env.auth.scope.tenant_id, env.auth.ids["admin"], "events-v1", filters
    )
    data = json.dumps(
        {"binding": context, "at": first["observed_at"], "id": first["id"]}, separators=(",", ":")
    ).encode()
    legacy = (
        base64.urlsafe_b64encode(data).decode().rstrip("=")
        + "."
        + proofs.cursor_signature(b"position:" + data)
    )
    assert fetch(env.auth.client, "/api/v1/events", after=legacy)["items"] == original[1:]
    page = fetch(env.auth.client, "/api/v1/events", responder_port=0, limit=1)
    assert page["next_cursor"]
    next_page = fetch(
        env.auth.client, "/api/v1/events", responder_port=0, after=page["next_cursor"]
    )
    assert len(next_page["items"]) == 1 and next_page["items"][0]["responder_port"] == 0
    assert (
        env.auth.client.get("/api/v1/events", params={"after": page["next_cursor"]}).status_code
        == 422
    )
    for name in ("origin_port", "responder_port"):
        for value in ("-1", "65536", "1.0", "+1", "true", "١", "1e2"):
            assert env.auth.client.get("/api/v1/events", params={name: value}).status_code == 422


def test_summary_read_holds_consistent_domain_view_during_concurrent_archive(sensor_env):
    env = sensor_env
    _, device = seed_peers(env)
    reached, release, writer_attempted = Event(), Event(), Event()
    reader_pid = writer_pid = None

    def hold(connection, cursor, statement, parameters, context, executemany):
        nonlocal reader_pid
        if "count(" in statement and "FROM devices" in statement:
            reader_pid = connection.connection.driver_connection.info.backend_pid
            reached.set()
            assert release.wait(10), "Concurrent summary test must release its reader"

    def observe_writer(connection, cursor, statement, parameters, context, executemany):
        nonlocal writer_pid
        if "audit_heads" in statement and "FOR NO KEY UPDATE" in statement:
            writer_pid = connection.connection.driver_connection.info.backend_pid
            writer_attempted.set()

    with TestClient(env.auth.app) as reader, TestClient(env.auth.app) as writer:
        signin(env.auth, client=reader)
        info = signin(env.auth, client=writer)
        event.listen(env.auth.engine, "after_cursor_execute", hold)
        event.listen(env.auth.engine, "before_cursor_execute", observe_writer)
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                reading = pool.submit(reader.get, SUMMARY)
                try:
                    assert reached.wait(5)
                    writing = pool.submit(
                        writer.post,
                        "/api/v1/devices/" + device + "/archive",
                        headers=mutation_headers(info),
                        json={"version": 1, "rationale": "Synthetic concurrent inventory update"},
                    )
                    assert writer_attempted.wait(5)
                    deadline = monotonic() + 0.5
                    with env.auth.engine.connect() as probe:
                        while True:
                            blockers = probe.scalar(
                                text("SELECT pg_blocking_pids(:writer_pid)"),
                                {"writer_pid": writer_pid},
                            )
                            if reader_pid in blockers:
                                break
                            assert monotonic() < deadline, (
                                "archive writer was not blocked by summary"
                            )
                            sleep(0.01)
                    assert not writing.done()
                finally:
                    release.set()
                result = reading.result(timeout=10)
                assert result.status_code == 200, result.text
                assert result.json()["inventory"] == {
                    "registered": "1",
                    "active": "1",
                    "archived": "0",
                }
                assert writing.result(timeout=10).status_code == 200
        finally:
            release.set()
            event.remove(env.auth.engine, "after_cursor_execute", hold)
            event.remove(env.auth.engine, "before_cursor_execute", observe_writer)
    assert fetch(env.auth.client, SUMMARY)["inventory"] == {
        "registered": "1",
        "active": "0",
        "archived": "1",
    }


def test_same_device_endpoints_remain_separate_by_original_segment_and_confidence(sensor_env):
    env = sensor_env
    _, device = seed_peers(env)
    path = "/api/v1/devices/" + device + "/peers"
    first = fetch(env.auth.client, path)["items"]
    segment = env.auth.client.post(
        "/api/v1/capture-segments",
        headers=mutation_headers(env.info),
        json={
            "slug": "peer-second",
            "name": "Synthetic second segment",
            "capture_scope": "Fictional metadata fixture boundary only",
        },
    )
    assert segment.status_code == 201, segment.text
    issued = env.auth.client.post(
        "/api/v1/sensors",
        headers=mutation_headers(env.info),
        json=sensor_body(env, slug="peer-second", capture_segment_id=segment.json()["id"]),
    )
    assert issued.status_code == 201, issued.text
    second_env = SensorEnvironment(
        env.auth, env.info, segment.json(), issued.json()["sensor"], issued.json()["token"]
    )
    descriptor = next(f for f in approved_fixtures() if f.fixture_id == "metadata-v1-peer-edges")
    registered = register(
        second_env,
        fixture_id=descriptor.fixture_id,
        manifest_sha256=descriptor.manifest_sha256,
        content_sha256=descriptor.content_sha256,
    )
    assert registered.status_code == 200, registered.text
    source = registered.json()["source"]
    at = source_time(source) - timedelta(seconds=10)
    with transaction(env.auth.engine) as session:
        create_mapping(
            session,
            env.auth.scope,
            env.auth.ids["admin"],
            MappingCreate(
                device_id=UUID(device),
                capture_segment_id=UUID(segment.json()["id"]),
                address="192.0.2.11",
                identity_confidence="medium",
                effective_from=at,
                rationale="Synthetic second segment with original medium confidence",
            ),
            at,
            uuid4(),
        )
    result = send(second_env, body(source, records=records("peer-edges")))
    assert result.status_code == 200 and result.json()["accepted_count"] == 5, result.text
    all_items = fetch(env.auth.client, path)["items"]
    assert len(all_items) == 8 and sum(int(i["event_count"]) for i in all_items) == 10
    assert fetch(env.auth.client, path, capture_segment_id=env.segment["id"])["items"] == first
    second = fetch(env.auth.client, path, capture_segment_id=segment.json()["id"])["items"]
    assert len(second) == 4
    for item in second:
        assert item["identity_confidence_counts"] == {
            "high": "0",
            "medium": item["event_count"],
            "low": "0",
            "unknown": "0",
        }
    assert fetch(env.auth.client, SUMMARY)["events"]["resolved_identity"] == "10"


def test_reverse_cursor_cannot_cross_typed_alert_parent_actor_or_page_purpose(sensor_env):
    env = sensor_env
    prepare(env, collide=True)
    alerts = fetch(env.auth.client, ALERTS)["items"]
    sensor = next(a for a in alerts if a["kind"] == "sensor")
    alert = next(a for a in alerts if a["kind"] == "network" and a["id"] == sensor["id"])
    other = next(a for a in alerts if a["kind"] == "network" and a["id"] != alert["id"])
    case = create(env, env.info)
    attached = write(
        env,
        env.info,
        INCIDENTS + "/" + case["incident_id"] + "/alerts",
        {
            "operation_id": str(uuid4()),
            "expected_version": 1,
            "rationale": "Synthetic cursor-bound manual correlation",
            "alert_kind": "network",
            "alert_id": alert["id"],
        },
        kind="manual",
    )
    assert attached.status_code == 200, attached.text
    path = ALERTS + "/" + alert["id"] + "/incidents"
    first = fetch(env.auth.client, path, kind="network", limit=1)
    cursor = first["next_cursor"]
    assert cursor
    assert len(fetch(env.auth.client, path, kind="network", after=cursor)["items"]) == 1
    assert env.auth.client.get(path, params={"kind": "sensor", "after": cursor}).status_code == 422
    assert (
        env.auth.client.get(
            ALERTS + "/" + other["id"] + "/incidents", params={"kind": "network", "after": cursor}
        ).status_code
        == 422
    )
    incident_cursor = fetch(env.auth.client, INCIDENTS, limit=1)["next_cursor"]
    assert incident_cursor
    assert (
        env.auth.client.get(path, params={"kind": "network", "after": incident_cursor}).status_code
        == 422
    )
    assert (
        env.auth.client.get(
            ALERTS + "/" + str(uuid4()) + "/incidents", params={"kind": "network", "after": cursor}
        ).status_code
        == 404
    )
    signin(env.auth, "analyst")
    assert env.auth.client.get(path, params={"kind": "network", "after": cursor}).status_code == 422
