from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from alembic import command
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.ingestion.models import EventIdentityCandidate, NetworkEvent
from mediguard_api.inventory.models import Device
from mediguard_contracts.fixture_catalog import approved_fixtures
from sqlalchemy import delete, event, inspect, select, text, update

from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.sensor_support import bearer
from tests.integration.test_event_snapshots import configuration
from tests.integration.test_failure_windows import records
from tests.integration.test_ingestion import body, send, source_time
from tests.integration.test_source_sessions import register

pytestmark = pytest.mark.postgres
PATH = "/api/v1/events"


def prepare(env, *, mapped=0, fixture="normal"):
    options = {}
    if fixture != "normal":
        item = next(f for f in approved_fixtures() if f.fixture_id == "metadata-v1-" + fixture)
        options = dict(
            fixture_id=item.fixture_id,
            manifest_sha256=item.manifest_sha256,
            content_sha256=item.content_sha256,
        )
    result = register(env, **options)
    assert result.status_code == 200, result.text
    source = result.json()["source"]
    if mapped:
        configuration(env, source, count=mapped)
    payload = body(source, **({"records": records(fixture)} if fixture != "normal" else {}))
    response = send(env, payload)
    assert response.status_code == 200, response.text
    identifiers = [item["event_id"] for item in response.json()["results"]]
    return source, identifiers


@pytest.mark.parametrize("role", ["admin", "analyst"])
def test_authorized_event_metadata_is_typed_exact_and_excludes_machine_secrets(sensor_env, role):
    env = sensor_env
    source, identifiers = prepare(env, mapped=1)
    signin(env.auth, role)
    page = env.auth.client.get(PATH)
    assert page.status_code == 200, page.text
    assert [item["id"] for item in page.json()["items"]] == identifiers
    result = env.auth.client.get(PATH + "/" + identifiers[0])
    assert result.status_code == 200, result.text
    item = result.json()
    assert item["observed_at"] == source["synthetic_start_at"]
    assert item["received_at"] == item["snapshot_at"] and item["received_at"] != item["observed_at"]
    assert item["origin_bytes"] == "0" and item["duration_ms"] == "125"
    assert item["service"] is None and item["source_type"] == "fixture"
    assert item["identity_status"] == "resolved" and item["baseline_reason"] == "active"
    assert len(item["candidates"]) == 1 and item["candidates"][0]["device_id"] == item["device_id"]
    assert item["mapping_revision_id"] == item["candidates"][0]["mapping_revision_id"]
    assert item["baseline_revision_id"] is not None
    for response in (page, result):
        assert (
            response.headers["cache-control"] == "no-store" and "set-cookie" not in response.headers
        )
        assert len(response.content) < 1_048_576
        for forbidden in (
            "accepted_credential_id",
            "record_hash",
            "tenant_id",
            "zeek_json",
            "lease_token",
        ):
            assert forbidden not in response.json() and forbidden not in response.text
        assert env.token not in response.text


@pytest.mark.parametrize("authority", ["anonymous", "viewer", "sensor", "foreign"])
def test_event_list_and_detail_authorization_and_tenant_fence(sensor_env, authority):
    env = sensor_env
    _, identifiers = prepare(env)
    headers = {}
    if authority in {"anonymous", "sensor"}:
        env.auth.client.cookies.clear()
        if authority == "sensor":
            headers = bearer(env)
    elif authority == "foreign":
        signin(env.auth, "foreign", tenant="lab-b")
    else:
        signin(env.auth, "viewer")
    page = env.auth.client.get(PATH, headers=headers)
    detail = env.auth.client.get(PATH + "/" + identifiers[0], headers=headers)
    if authority == "foreign":
        assert page.status_code == 200 and page.json()["items"] == []
        assert detail.status_code == 404 and identifiers[0] not in detail.text
        filtered = env.auth.client.get(PATH, params={"sensor_id": env.sensor["id"]})
        assert filtered.status_code == 200 and filtered.json()["items"] == []
    else:
        expected = 403 if authority == "viewer" else 401
        assert page.status_code == detail.status_code == expected
        assert identifiers[0] not in page.text + detail.text


def test_time_keyset_pages_handle_ties_limits_and_immutable_filter_binding(sensor_env):
    env = sensor_env
    _, identifiers = prepare(env, fixture="failure-ties")
    found, cursor = [], None
    while True:
        query = {"limit": 2, "transport": "tcp"}
        if cursor:
            query["after"] = cursor
        reply = env.auth.client.get(PATH, params=query)
        assert reply.status_code == 200, reply.text
        found.extend(item["id"] for item in reply.json()["items"])
        cursor = reply.json()["next_cursor"]
        if not cursor:
            break
        if len(found) == 2:
            first_cursor = cursor
            bad = env.auth.client.get(
                PATH, params={"limit": 2, "transport": "udp", "after": cursor}
            )
            assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_cursor"
    with transaction(env.auth.engine) as session:
        expected = list(
            session.scalars(
                select(NetworkEvent.id)
                .where(NetworkEvent.tenant_id == env.auth.scope.tenant_id)
                .order_by(NetworkEvent.observed_at.desc(), NetworkEvent.id.desc())
            )
        )
    assert found == [str(item) for item in expected] and set(found) == set(identifiers)
    larger = env.auth.client.get(
        PATH, params={"limit": 100, "transport": "tcp", "after": first_cursor}
    )
    assert larger.status_code == 200
    assert [item["id"] for item in larger.json()["items"]] == found[2:]
    assert larger.json()["next_cursor"] is None


def test_cursor_cannot_move_between_users_tenants_or_edited_positions(sensor_env):
    env = sensor_env
    prepare(env, fixture="failure-ties")
    cursor = env.auth.client.get(PATH, params={"limit": 1}).json()["next_cursor"]
    changed = ("A" if cursor[0] != "A" else "B") + cursor[1:]
    assert env.auth.client.get(PATH, params={"after": changed}).status_code == 422
    for role, tenant in [("analyst", "lab-a"), ("foreign", "lab-b")]:
        signin(env.auth, role, tenant=tenant)
        result = env.auth.client.get(PATH, params={"after": cursor})
        assert result.status_code == 422 and cursor not in result.text


@pytest.mark.parametrize(
    "query",
    [
        {"limit": "0"},
        {"limit": "101"},
        {"limit": "1.0"},
        {"limit": "nan"},
        {"limit": "9" * 100},
        {"after": "arbitrary-private-value"},
        {"tenant_id": "arbitrary-private-value"},
        {"origin_ip": "not-an-address"},
        {"transport": "arbitrary-private-value"},
        {"observed_from": "123456"},
        {"observed_from": "2026-11-05T00:00:00"},
        {"observed_from": "0001-01-01T00:00:00+01:00"},
        {"observed_until": "9999-12-31T23:59:59-01:00"},
        {"observed_from": "2026-11-05T00:00:00.1234567Z"},
        {"observed_until": "2026-11-05T00:00:00.123456789Z"},
        {"observed_from": "2026-11-06T00:00:00Z", "observed_until": "2026-11-05T00:00:00Z"},
    ],
)
def test_closed_event_filters_reject_unsafe_or_malformed_queries_without_echo(sensor_env, query):
    result = sensor_env.auth.client.get(PATH, params=query)
    assert result.status_code == 422, result.text
    assert "arbitrary-private-value" not in result.text


def test_duplicate_filters_and_detail_query_overrides_are_rejected(sensor_env):
    env = sensor_env
    _, identifiers = prepare(env)
    result = env.auth.client.get(PATH, params=[("limit", "1"), ("limit", "2")])
    assert result.status_code == 422
    assert (
        env.auth.client.get(PATH + "/" + identifiers[0], params={"tenant_id": "hidden"}).status_code
        == 422
    )


def test_event_filters_are_half_open_and_normalize_timezone_without_reinterpreting_history(
    sensor_env,
):
    env = sensor_env
    source, identifiers = prepare(env, mapped=2)
    detail = env.auth.client.get(PATH + "/" + identifiers[0]).json()
    assert detail["identity_status"] == "ambiguous" and detail["device_id"] is None
    assert len(detail["candidates"]) == 2 and detail["baseline_reason"] == "identity_unresolved"
    at = source_time(source)
    matches = {
        "observed_from": at.isoformat(),
        "observed_until": (at + timedelta(microseconds=1)).isoformat(),
        "source_session_id": source["id"],
        "sensor_id": env.sensor["id"],
        "capture_segment_id": env.segment["id"],
        "origin_ip": "192.0.2.11",
        "responder_ip": "198.51.100.20",
        "transport": "tcp",
        "identity_status": "ambiguous",
        "time_quality": "skew_suspected",
    }
    response = env.auth.client.get(PATH, params=matches)
    assert (
        response.status_code == 200
        and [item["id"] for item in response.json()["items"]] == identifiers
    )
    assert (
        env.auth.client.get(PATH, params={"observed_until": at.isoformat()}).json()["items"] == []
    )
    assert env.auth.client.get(PATH, params={"device_id": str(uuid4())}).json()["items"] == []
    with transaction(env.auth.engine) as session:
        session.execute(
            update(Device)
            .where(Device.tenant_id == env.auth.scope.tenant_id)
            .values(archived_at=env.auth.clock(), archive_reason="Synthetic historical archive")
        )
    assert env.auth.client.get(PATH + "/" + identifiers[0]).json() == detail


def test_missing_candidate_history_fails_safely_and_does_not_invent_identity(sensor_env):
    env = sensor_env
    _, identifiers = prepare(env, mapped=1)
    with transaction(env.auth.engine) as session:
        session.execute(
            delete(EventIdentityCandidate).where(
                EventIdentityCandidate.tenant_id == env.auth.scope.tenant_id
            )
        )
    result = env.auth.client.get(PATH + "/" + identifiers[0])
    assert result.status_code == 503 and result.json()["error"]["code"] == "evidence_unavailable"
    assert "192.0.2.11" not in result.text


def test_stored_int64_and_decimal_boundaries_serialize_without_browser_rounding(sensor_env):
    env = sensor_env
    _, identifiers = prepare(env)
    duration = Decimal("0." + "0" * 67 + "123456789012345678901234567890")
    with transaction(env.auth.engine) as session:
        # Deliberate stored-column boundary fixture, not a claimed native Zeek replay.
        session.execute(
            update(NetworkEvent)
            .where(NetworkEvent.tenant_id == env.auth.scope.tenant_id)
            .values(origin_bytes=2**63 - 1, duration_ms=duration)
        )
    response = env.auth.client.get(PATH + "/" + identifiers[0])
    assert response.status_code == 200, response.text
    assert response.json()["origin_bytes"] == "9223372036854775807"
    assert Decimal(response.json()["duration_ms"]) == duration


def test_metadata_budget_is_shared_by_list_and_detail_and_has_safe_429(sensor_env):
    env = sensor_env
    _, identifiers = prepare(env)
    for index in range(120):
        result = env.auth.client.get(PATH if index % 2 else PATH + "/" + identifiers[0])
        assert result.status_code == 200
    result = env.auth.client.get(PATH)
    assert result.status_code == 429 and int(result.headers["retry-after"]) > 0
    assert identifiers[0] not in result.text
    env.auth.clock.now += timedelta(seconds=61)
    assert env.auth.client.get(PATH).status_code == 200


def test_event_browse_index_upgrade_preserves_facts_and_audit(sensor_env):
    env = sensor_env
    _, identifiers = prepare(env)
    before = env.auth.client.get(PATH + "/" + identifiers[0]).json()
    with transaction(env.auth.engine) as session:
        audit_before = verify_chain(session, env.auth.scope)
    with env.auth.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0013_sensor_gaps")
        assert "ix_events_tenant_observed" not in {
            item["name"] for item in inspect(connection).get_indexes("network_events")
        }
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    assert env.auth.client.get(PATH + "/" + identifiers[0]).json() == before
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope) == audit_before


def test_query_deadline_fails_safely_and_resets_after_rollback(sensor_env):
    env = sensor_env
    prepare(env)
    with env.auth.engine.connect() as connection:
        original = connection.scalar(text("SELECT current_setting('statement_timeout')"))

    def slow(connection, cursor, statement, parameters, context, executemany):
        if "FROM network_events" in statement:
            return "SELECT pg_sleep(10)", ()
        return statement, parameters

    event.listen(env.auth.engine, "before_cursor_execute", slow, retval=True)
    try:
        result = env.auth.client.get(PATH)
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", slow)
    assert result.status_code == 503
    assert "pg_sleep" not in result.text and "statement_timeout" not in result.text
    assert env.auth.client.get(PATH).status_code == 200
    with env.auth.engine.connect() as connection:
        assert connection.scalar(text("SELECT current_setting('statement_timeout')")) == original


@pytest.mark.parametrize("change", ["role", "expiry"])
def test_current_authority_is_rechecked_for_both_event_routes(sensor_env, change):
    from fastapi.testclient import TestClient

    env = sensor_env
    _, identifiers = prepare(env)
    with TestClient(env.auth.app) as client:
        signin(env.auth, "analyst", client=client)
        assert client.get(PATH).status_code == 200
        if change == "role":
            changed = env.auth.client.patch(
                "/api/v1/users/" + str(env.auth.ids["analyst"]),
                headers=mutation_headers(env.info),
                json={"version": 1, "role": "viewer"},
            )
            assert changed.status_code == 200
        else:
            env.auth.clock.now += timedelta(seconds=env.auth.settings.session_ttl_seconds)
        for target in [PATH, PATH + "/" + identifiers[0]]:
            response = client.get(target)
            assert response.status_code == 401 and identifiers[0] not in response.text


def test_truncated_ambiguity_exposes_only_the_stored_bounded_historical_candidates(sensor_env):
    env = sensor_env
    source = register(env).json()["source"]
    devices, _ = configuration(env, source, count=101, baseline="missing")
    accepted = send(env, body(source))
    assert accepted.status_code == 200
    identifier = accepted.json()["results"][0]["event_id"]
    response = env.auth.client.get(PATH + "/" + identifier)
    assert response.status_code == 200, response.text
    item = response.json()
    assert item["identity_status"] == "ambiguous" and item["device_id"] is None
    assert item["candidate_count_lower_bound"] == 101 and item["candidates_truncated"]
    assert len(item["candidates"]) == 100
    assert {candidate["device_id"] for candidate in item["candidates"]}.issubset(
        {str(d) for d in devices}
    )
    assert len(response.content) < 1_048_576
