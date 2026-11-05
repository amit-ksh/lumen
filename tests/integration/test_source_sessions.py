from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.sources.models import SourceSession
from mediguard_contracts.fixture_catalog import approved_fixtures
from sqlalchemy import event, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from tests.integration.auth_support import mutation_headers, signin
from tests.integration.sensor_support import bearer, heartbeat_body, sensor_body

pytestmark = pytest.mark.postgres
PATH = "/api/v1/sensor/source-sessions"
CATALOG = "/api/v1/sensor/source-inputs"


def body(**overrides):
    fixture = approved_fixtures()[0]
    return {
        "mode": "fixture",
        "fixture_id": fixture.fixture_id,
        "manifest_sha256": fixture.manifest_sha256,
        "content_sha256": fixture.content_sha256,
        **overrides,
    }


def register(env, **overrides):
    return env.auth.client.post(PATH, headers=bearer(env), json=body(**overrides))


def counts(env):
    with transaction(env.auth.engine) as session:
        return (
            session.scalar(
                select(func.count())
                .select_from(SourceSession)
                .where(SourceSession.tenant_id == env.auth.scope.tenant_id)
            ),
            verify_chain(session, env.auth.scope).checked_count,
        )


def another_sensor(env, *, foreign=False, mode="fixture"):
    auth = env.auth
    info = signin(auth, "foreign", tenant="lab-b") if foreign else env.info
    segment_id = env.segment["id"]
    if foreign:
        segment = auth.client.post(
            "/api/v1/capture-segments",
            headers=mutation_headers(info),
            json={
                "slug": "source-foreign",
                "name": "Fictional foreign scope",
                "capture_scope": "Synthetic source test only",
            },
        )
        assert segment.status_code == 201
        segment_id = segment.json()["id"]
    response = auth.client.post(
        "/api/v1/sensors",
        headers=mutation_headers(info),
        json=sensor_body(
            env,
            slug="other-" + mode.replace("_", "-"),
            capture_mode=mode,
            capture_segment_id=segment_id,
        ),
    )
    assert response.status_code == 201
    return response.json()


def test_registration_is_durable_recoverable_and_not_heartbeat(sensor_env):
    env = sensor_env
    catalog = env.auth.client.get(CATALOG, headers=bearer(env))
    assert catalog.status_code == 200 and len(catalog.json()["inputs"]) == len(approved_fixtures())
    assert {item["fixture_id"] for item in catalog.json()["inputs"]} == {
        item.fixture_id for item in approved_fixtures()
    }
    assert "stable_record_keys" not in catalog.text and "SyntheticC001" not in catalog.text
    before = counts(env)
    first = register(env)
    assert first.status_code == 200 and first.json()["outcome"] == "registered"
    source = first.json()["source"]
    assert source["tenant_id"] == str(env.auth.scope.tenant_id)
    assert (
        source["sensor_id"] == env.sensor["id"]
        and source["capture_segment_id"] == env.segment["id"]
    )
    assert source["simulation_run_id"] is None and source["source_type"] == "fixture"
    assert source["created_at"] != source["synthetic_start_at"]
    env.auth.clock.now += timedelta(seconds=20)
    # Treat the first response as lost: a fresh request recovers the same committed identity.
    retry = register(env)
    assert retry.json() == {"outcome": "existing", "source": source}
    detail = env.auth.client.get(PATH + "/" + source["id"], headers=bearer(env))
    assert detail.json() == source and detail.headers["cache-control"] == "no-store"
    assert "set-cookie" not in first.headers and env.token not in first.text
    assert counts(env) == (before[0] + 1, before[1] + 1)
    sensor = env.auth.client.get("/api/v1/sensors/" + env.sensor["id"]).json()
    assert sensor["last_seen_at"] is None and sensor["heartbeat_sequence"] == 0
    with transaction(env.auth.engine) as session:
        audit = session.scalar(
            select(AuditEvent).where(
                AuditEvent.tenant_id == env.auth.scope.tenant_id,
                AuditEvent.resource_id == UUID(source["id"]),
            )
        )
        assert audit.action == "source.registered" and audit.actor_type == "system"
        assert env.token not in str(audit.details)


def test_intentional_runs_and_concurrent_retries_have_exactly_one_identity(sensor_env):
    env = sensor_env
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: register(env), range(4)))
    assert all(response.status_code == 200 for response in results)
    assert len({response.json()["source"]["id"] for response in results}) == 1
    assert sum(response.json()["outcome"] == "registered" for response in results) == 1
    run = str(uuid4())
    first = register(env, simulation_run_id=run).json()["source"]
    assert register(env, simulation_run_id=run).json()["source"] == first
    assert first["id"] != results[0].json()["source"]["id"] and counts(env)[0] == 2


def test_transport_loss_after_commit_recovers_without_another_source_or_audit(sensor_env):
    env = sensor_env
    before = counts(env)

    async def drop(scope, receive, send):
        async def transport(message):
            if message["type"] == "http.response.start" and message["status"] == 200:
                raise ConnectionResetError("response-loss-sentinel")
            await send(message)

        await env.auth.app(scope, receive, transport)

    with TestClient(drop, raise_server_exceptions=False) as client:
        response = client.post(PATH, headers=bearer(env), json=body())
    assert response.status_code == 500 and "source" not in response.text
    assert counts(env) == (before[0] + 1, before[1] + 1)
    recovered = register(env)
    assert recovered.status_code == 200 and recovered.json()["outcome"] == "existing"
    assert counts(env) == (before[0] + 1, before[1] + 1)


def test_source_registration_and_revocation_have_one_valid_serial_order(sensor_env):
    env = sensor_env
    before = counts(env)

    def act(operation):
        if operation == "register":
            return register(env)
        return env.auth.client.post(
            "/api/v1/sensors/" + env.sensor["id"] + "/revoke-token",
            headers=mutation_headers(env.info),
            json={"version": 1, "rationale": "Synthetic registration revocation race"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        source, revoked = list(pool.map(act, ["register", "revoke"]))
    assert revoked.status_code == 200 and source.status_code in {200, 401}
    assert counts(env) == (
        before[0] + (source.status_code == 200),
        before[1] + 1 + (source.status_code == 200),
    )
    assert register(env).status_code == 401


@pytest.mark.parametrize("field", ["manifest_sha256", "content_sha256"])
def test_conflicting_new_or_reused_input_pins_never_create_more_sources(sensor_env, field):
    env = sensor_env
    assert register(env, **{field: "a" * 64}).status_code == 409
    assert counts(env)[0] == 0
    assert register(env).status_code == 200
    before = counts(env)
    assert register(env, **{field: "b" * 64}).status_code == 409
    assert counts(env) == before


@pytest.mark.parametrize(
    "field",
    [
        "tenant_id",
        "sensor_id",
        "capture_segment_id",
        "source_id",
        "uid",
        "synthetic_start_at",
        "synthetic_end_at",
        "manifest",
        "packet_bytes",
        "payload",
    ],
)
def test_request_authority_clock_and_payload_extensions_are_rejected(sensor_env, field, caplog):
    env = sensor_env
    response = register(env, **{field: "untrusted-source-sentinel"})
    assert response.status_code == 422 and counts(env)[0] == 0
    assert "untrusted-source-sentinel" not in response.text + caplog.text


def test_machine_operations_never_accept_user_cookie_or_query_token(sensor_env):
    env = sensor_env
    for method, path, payload in [
        ("GET", CATALOG, None),
        ("POST", PATH, body()),
        ("GET", PATH + "/" + str(uuid4()), None),
    ]:
        denied = env.auth.client.request(method, path, json=payload)
        assert denied.status_code == 401 and denied.headers["www-authenticate"] == "Bearer"
    assert env.auth.client.get(CATALOG, params={"token": env.token}).status_code == 401
    assert env.auth.client.get(PATH + "/" + str(uuid4()), headers=bearer(env)).status_code == 404
    assert env.auth.client.get(PATH + "/invalid", headers=bearer(env)).status_code == 422


@pytest.mark.parametrize("foreign", [False, True])
def test_source_ids_are_scoped_to_exact_credential_sensor_not_only_tenant(sensor_env, foreign):
    env = sensor_env
    local = register(env).json()["source"]
    other = another_sensor(env, foreign=foreign)
    headers = {"Authorization": "Bearer " + other["token"]}
    assert env.auth.client.get(PATH + "/" + local["id"], headers=headers).status_code == 404
    own = env.auth.client.post(PATH, headers=headers, json=body()).json()["source"]
    assert own["id"] != local["id"] and own["sensor_id"] == other["sensor"]["id"]
    assert env.auth.client.get(PATH + "/" + own["id"], headers=bearer(env)).status_code == 404


@pytest.mark.parametrize("mode", ["live", "pcap_replay"])
def test_unverified_declared_capture_mode_cannot_enable_source_registration(sensor_env, mode):
    env = sensor_env
    other = another_sensor(env, mode=mode)
    response = env.auth.client.post(
        PATH, headers={"Authorization": "Bearer " + other["token"]}, json=body()
    )
    assert response.status_code == 409 and counts(env)[0] == 0
    assert register(env, mode=mode).status_code == 422


def test_rotation_preserves_source_identity_but_revocation_blocks_every_operation(sensor_env):
    env = sensor_env
    original = register(env).json()["source"]
    path = "/api/v1/sensors/" + env.sensor["id"]
    rotated = env.auth.client.post(
        path + "/rotate-token",
        headers=mutation_headers(env.info),
        json={"version": 1, "rationale": "Synthetic source key rotation"},
    )
    assert rotated.status_code == 200
    assert register(env).status_code == 401
    env.token = rotated.json()["token"]
    assert register(env).json()["source"] == original
    revoked = env.auth.client.post(
        path + "/revoke-token",
        headers=mutation_headers(env.info),
        json={"version": 2, "rationale": "Synthetic source key revocation"},
    )
    assert revoked.status_code == 200
    for method, suffix, payload in [
        ("GET", CATALOG, None),
        ("POST", PATH, body()),
        ("GET", PATH + "/" + original["id"], None),
    ]:
        assert (
            env.auth.client.request(method, suffix, headers=bearer(env), json=payload).status_code
            == 401
        )


def test_clock_fault_and_unknown_fixture_are_safe_and_existing_ack_is_immutable(sensor_env):
    env = sensor_env
    assert register(env, fixture_id="unreviewed-source").status_code == 404
    now = env.auth.clock.now
    env.auth.clock.now -= timedelta(seconds=1)
    assert register(env).status_code == 503 and counts(env)[0] == 0
    env.auth.clock.now = now
    original = register(env).json()["source"]
    env.auth.clock.now -= timedelta(seconds=1)
    assert register(env).json()["source"] == original


def test_committed_source_is_recoverable_after_catalog_upgrade(sensor_env, monkeypatch):
    env = sensor_env
    original = register(env).json()["source"]
    monkeypatch.setattr("mediguard_api.sources.service.approved_fixtures", lambda: ())
    assert register(env).json()["source"] == original
    assert register(env, simulation_run_id=str(uuid4())).status_code == 404


def test_audit_or_final_commit_failure_never_acknowledges_or_persists_source(
    sensor_env, monkeypatch, caplog
):
    from mediguard_api.sources import service

    env = sensor_env
    before = counts(env)
    original = service.append_audit

    def audited(*args, **kwargs):
        original(*args, **kwargs)
        args[0].info["fail_source_commit"] = True

    def fail_commit(session):
        if session.info.get("fail_source_commit"):
            raise SQLAlchemyError("sensitive-source-commit-sentinel")

    monkeypatch.setattr(service, "append_audit", audited)
    event.listen(Session, "before_commit", fail_commit)
    try:
        response = register(env)
    finally:
        event.remove(Session, "before_commit", fail_commit)
    assert response.status_code == 503 and counts(env) == before
    assert "sensitive-source-commit-sentinel" not in response.text + caplog.text

    def fail_audit(*args, **kwargs):
        raise RuntimeError("sensitive-source-audit-sentinel")

    monkeypatch.setattr(service, "append_audit", fail_audit)
    response = register(env)
    assert response.status_code == 500 and counts(env) == before
    assert "sensitive-source-audit-sentinel" not in response.text + caplog.text


def test_request_bounds_duplicate_keys_and_source_budget_do_not_consume_contact_budget(sensor_env):
    env = sensor_env
    assert (
        env.auth.client.post(
            PATH, headers={**bearer(env), "Content-Type": "application/json"}, content=b"x" * 4097
        ).status_code
        == 413
    )
    assert (
        env.auth.client.post(
            PATH,
            headers={**bearer(env), "Content-Type": "application/json"},
            content=b'{"mode":"fixture","mode":"live"}',
        ).status_code
        == 400
    )
    for _ in range(60):
        assert env.auth.client.get(CATALOG, headers=bearer(env)).status_code == 200
    exhausted = env.auth.client.get(CATALOG, headers=bearer(env))
    assert exhausted.status_code == 429 and int(exhausted.headers["retry-after"]) > 0
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
        ).status_code
        == 200
    )
