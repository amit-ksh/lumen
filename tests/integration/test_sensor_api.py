import base64
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import transaction
from mediguard_api.main import create_app
from mediguard_api.sensors.models import Sensor, SensorCredential, SensorHeartbeat
from mediguard_api.sensors.proofs import SensorProofs
from sqlalchemy import event, func, select

from tests.integration.auth_support import COOKIE, ORIGIN, mutation_headers, signin
from tests.integration.sensor_support import SensorEnvironment, bearer, heartbeat_body, sensor_body

pytestmark = pytest.mark.postgres


def detail(env: SensorEnvironment) -> dict:
    response = env.auth.client.get(f"/api/v1/sensors/{env.sensor['id']}")
    assert response.status_code == 200, response.text
    return response.json()


def operations(env: SensorEnvironment) -> list[tuple[str, str, dict | None]]:
    path = f"/api/v1/sensors/{env.sensor['id']}"
    return [
        ("GET", "/api/v1/sensors", None),
        ("GET", path, None),
        ("POST", "/api/v1/sensors", sensor_body(env, slug="other-fixture")),
        ("PATCH", path, {"version": 1, "name": "Fictional renamed"}),
        (
            "POST",
            path + "/rotate-token",
            {"version": 1, "rationale": "Synthetic credential rotation"},
        ),
        (
            "POST",
            path + "/revoke-token",
            {"version": 1, "rationale": "Synthetic credential revocation"},
        ),
    ]


def test_one_time_token_hash_only_registry_summary_and_reported_contact(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    summary = detail(env)
    assert summary == env.sensor and summary["capture_mode"] == "fixture"
    assert summary["health"]["state"] == "unknown" and summary["credential_status"] == "active"
    assert summary["reported_diagnostics"] is None and summary["last_seen_at"] is None
    assert "unverified" in summary["coverage_note"]
    assert env.token not in str(summary) and "token_hash" not in str(summary)
    with transaction(env.auth.engine) as session:
        credential = session.scalar(
            select(SensorCredential).where(
                SensorCredential.tenant_id == env.auth.scope.tenant_id,
                SensorCredential.sensor_id == UUID(env.sensor["id"]),
            )
        )
        assert credential.token_hash == env.auth.app.state.sensor_proofs.stored_hash(env.token)
        assert (
            env.token != credential.token_hash
            and credential.key_id == env.auth.app.state.sensor_proofs.key_id
        )
        before = verify_chain(session, env.auth.scope).checked_count
    payload = heartbeat_body(
        forwarder_version="0.0.0-test", reported_capture_state="not_applicable", pending_records=2
    )
    response = env.auth.client.post(
        "/api/v1/sensor/heartbeat",
        headers={**bearer(env), "Origin": "https://untrusted.test"},
        json=payload,
    )
    assert response.status_code == 200 and response.json()["outcome"] == "accepted"
    assert response.headers["cache-control"] == "no-store" and "set-cookie" not in response.headers
    current = detail(env)
    assert (
        current["health"]["state"] == "recent"
        and current["version"] == 1
        and current["heartbeat_sequence"] == 1
    )
    assert current["last_seen_at"] == response.json()["received_at"]
    assert current["reported_diagnostics"]["pending_records"] == 2
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).checked_count == before


def test_every_registry_endpoint_requires_user_auth_and_heartbeat_requires_sensor_auth(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    env.auth.client.cookies.clear()
    for method, path, payload in operations(env):
        assert (
            env.auth.client.request(
                method, path, json=payload, headers={"Origin": ORIGIN}
            ).status_code
            == 401
        )
    assert env.auth.client.get("/api/v1/sensors", headers=bearer(env)).status_code == 401
    signin(env.auth)
    user_cookie = env.auth.client.cookies[COOKIE]
    for headers in [{}, {"Authorization": "Bearer " + user_cookie}]:
        response = env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=headers, json=heartbeat_body()
        )
        assert response.status_code == 401 and response.headers["www-authenticate"] == "Bearer"
    env.auth.client.cookies.clear()
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", params={"token": env.token}, json=heartbeat_body()
        ).status_code
        == 401
    )


@pytest.mark.parametrize("role", ["viewer", "analyst", "admin"])
def test_registry_roles_read_all_summaries_and_deny_nonadmin_mutations(
    sensor_env: SensorEnvironment, role: str
) -> None:
    env = sensor_env
    env.auth.client.cookies.clear()
    info = signin(env.auth, role)
    for method, path, payload in operations(env):
        if method != "GET" and role == "admin":
            continue
        response = env.auth.client.request(
            method, path, json=payload, headers=mutation_headers(info)
        )
        assert response.status_code == (200 if method == "GET" else 403)


@pytest.mark.parametrize("missing", ["csrf", "origin"])
def test_every_sensor_admin_mutation_requires_csrf_and_origin(
    sensor_env: SensorEnvironment, missing: str
) -> None:
    env = sensor_env
    headers = mutation_headers(env.info)
    del headers["X-CSRF-Token" if missing == "csrf" else "Origin"]
    for method, path, payload in operations(env):
        if method != "GET":
            assert (
                env.auth.client.request(method, path, json=payload, headers=headers).status_code
                == 403
            )


def test_rotation_revoke_repeat_revoke_and_reissue_preserve_sensor_identity(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    headers = mutation_headers(env.info)
    nonce = heartbeat_body()
    original = env.auth.client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(env), json=nonce
    ).json()
    path = f"/api/v1/sensors/{env.sensor['id']}"
    rotated = env.auth.client.post(
        path + "/rotate-token",
        headers=headers,
        json={"version": 1, "rationale": "Synthetic token rotation"},
    )
    assert rotated.status_code == 200 and rotated.headers["cache-control"] == "no-store"
    second = rotated.json()["token"]
    assert second != env.token and rotated.json()["sensor"]["version"] == 2
    assert rotated.json()["sensor"]["last_seen_at"] == original["received_at"]
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
        ).status_code
        == 401
    )
    duplicate = env.auth.client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(env, second), json=nonce
    )
    assert duplicate.status_code == 200 and duplicate.json()["outcome"] == "duplicate"
    assert duplicate.json()["received_at"] == original["received_at"]
    assert (
        env.auth.client.post(
            path + "/rotate-token",
            headers=headers,
            json={"version": 1, "rationale": "Synthetic stale retry"},
        ).status_code
        == 409
    )
    revoked = env.auth.client.post(
        path + "/revoke-token",
        headers=headers,
        json={"version": 2, "rationale": "Synthetic token revocation"},
    )
    assert (
        revoked.status_code == 200
        and revoked.json()["credential_status"] == "revoked"
        and revoked.json()["version"] == 3
    )
    repeat = env.auth.client.post(
        path + "/revoke-token",
        headers=headers,
        json={"version": 3, "rationale": "Synthetic repeated revoke"},
    )
    assert repeat.status_code == 200 and repeat.json()["version"] == 3
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env, second), json=heartbeat_body()
        ).status_code
        == 401
    )
    reissued = env.auth.client.post(
        path + "/rotate-token",
        headers=headers,
        json={"version": 3, "rationale": "Synthetic token reissue"},
    )
    assert reissued.status_code == 200 and reissued.json()["sensor"]["id"] == env.sensor["id"]
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat",
            headers=bearer(env, reissued.json()["token"]),
            json=heartbeat_body(),
        ).status_code
        == 200
    )
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
        assert (
            session.scalar(
                select(func.count())
                .select_from(SensorCredential)
                .where(
                    SensorCredential.tenant_id == env.auth.scope.tenant_id,
                    SensorCredential.sensor_id == UUID(env.sensor["id"]),
                    SensorCredential.revoked_at.is_(None),
                )
            )
            == 1
        )


def test_heartbeat_retry_conflict_and_newer_receipt_cannot_be_overwritten(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    first_body = heartbeat_body(pending_records=3)
    first = env.auth.client.post("/api/v1/sensor/heartbeat", headers=bearer(env), json=first_body)
    assert first.status_code == 200
    env.auth.clock.now += timedelta(seconds=181)
    duplicate = env.auth.client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(env), json=first_body
    )
    assert (
        duplicate.status_code == 200
        and duplicate.json()["received_at"] == first.json()["received_at"]
    )
    assert detail(env)["health"]["state"] == "stale"
    conflict = env.auth.client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(env), json={**first_body, "pending_records": 4}
    )
    assert (
        conflict.status_code == 409 and conflict.json()["error"]["code"] == "heartbeat_key_conflict"
    )
    newer = env.auth.client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
    )
    assert newer.status_code == 200
    env.auth.clock.now += timedelta(seconds=1)
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env), json=first_body
        ).json()["outcome"]
        == "duplicate"
    )
    current = detail(env)
    assert (
        current["last_seen_at"] == newer.json()["received_at"]
        and current["heartbeat_sequence"] == 2
    )
    assert current["reported_diagnostics"]["pending_records"] is None
    with transaction(env.auth.engine) as session:
        receipts = list(
            session.scalars(
                select(SensorHeartbeat)
                .where(
                    SensorHeartbeat.tenant_id == env.auth.scope.tenant_id,
                    SensorHeartbeat.sensor_id == UUID(env.sensor["id"]),
                )
                .order_by(SensorHeartbeat.sequence)
            )
        )
        assert len(receipts) == 2 and receipts[1].previous_received_at == receipts[0].received_at


def test_contact_grace_stale_and_clock_regression_are_server_controlled(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    created = env.auth.clock()
    env.auth.clock.now = created + timedelta(seconds=180)
    assert detail(env)["health"]["state"] == "unknown"
    env.auth.clock.now += timedelta(microseconds=1)
    assert detail(env)["health"]["reason"] == "never_seen_overdue"
    first = env.auth.client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
    )
    assert first.status_code == 200 and detail(env)["health"]["state"] == "recent"
    env.auth.clock.now += timedelta(seconds=180)
    assert detail(env)["health"]["state"] == "recent"
    env.auth.clock.now += timedelta(microseconds=1)
    assert detail(env)["health"]["state"] == "stale"
    env.auth.clock.now = created - timedelta(seconds=1)
    assert detail(env)["health"]["reason"] == "server_clock_uncertain"
    rejected = env.auth.client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
    )
    assert rejected.status_code == 503 and rejected.json()["error"]["code"] == "clock_not_ready"
    assert detail(env)["heartbeat_sequence"] == 1


def test_clock_before_current_credential_is_uncertain_and_cannot_create_receipt(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    start = env.auth.clock()
    env.auth.clock.now += timedelta(seconds=10)
    rotated = env.auth.client.post(
        f"/api/v1/sensors/{env.sensor['id']}/rotate-token",
        headers=mutation_headers(env.info),
        json={"version": 1, "rationale": "Synthetic clock boundary rotation"},
    )
    assert rotated.status_code == 200
    token = rotated.json()["token"]
    env.auth.clock.now = start + timedelta(seconds=5)
    assert detail(env)["health"]["reason"] == "server_clock_uncertain"
    response = env.auth.client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(env, token), json=heartbeat_body()
    )
    assert response.status_code == 503 and response.json()["error"]["code"] == "clock_not_ready"
    assert detail(env)["heartbeat_sequence"] == 0
    env.auth.clock.now = start + timedelta(seconds=10)
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env, token), json=heartbeat_body()
        ).status_code
        == 200
    )


def test_foreign_sensor_resource_and_parent_ids_cannot_select_authority(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    env.auth.client.cookies.clear()
    info = signin(env.auth, "foreign", tenant="lab-b")
    headers = mutation_headers(info)
    assert (
        env.auth.client.get("/api/v1/sensors", params={"after": env.sensor["id"]}).json()["items"]
        == []
    )
    for method, path, payload in operations(env):
        if path == "/api/v1/sensors":
            if method == "POST":
                assert env.auth.client.post(path, headers=headers, json=payload).status_code == 404
            continue
        assert (
            env.auth.client.request(method, path, json=payload, headers=headers).status_code == 404
        )
    spoofed = env.auth.client.post(
        "/api/v1/sensor/heartbeat",
        headers=bearer(env),
        json=heartbeat_body(
            sensor_id=str(uuid4()), tenant_id=str(env.auth.foreign_scope.tenant_id)
        ),
    )
    assert spoofed.status_code == 422
    assert env.auth.client.get("/api/v1/sensors").json()["items"] == []


def test_forged_proof_fails_before_any_db_query_and_signed_foreign_locator_denies(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    raw = bytearray(base64.urlsafe_b64decode(env.token[5:] + "=="))
    raw[0] ^= 1
    forged = "mgs1." + base64.urlsafe_b64encode(raw).decode().rstrip("=")
    queries = []

    def observe(*args):
        queries.append(1)

    event.listen(env.auth.engine, "before_cursor_execute", observe)
    try:
        rejected = env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env, forged), json=heartbeat_body()
        )
    finally:
        event.remove(env.auth.engine, "before_cursor_execute", observe)
    assert rejected.status_code == 401 and queries == []
    locator = env.auth.app.state.sensor_proofs.locate(env.token)
    not_stored = env.auth.app.state.sensor_proofs.issue(
        locator.tenant_id, locator.sensor_id, locator.credential_id
    )
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env, not_stored), json=heartbeat_body()
        ).status_code
        == 401
    )
    signed = env.auth.app.state.sensor_proofs.issue(
        env.auth.foreign_scope.tenant_id, UUID(env.sensor["id"]), uuid4()
    )
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env, signed), json=heartbeat_body()
        ).status_code
        == 401
    )


def test_key_change_and_missing_key_are_visible_and_require_reissue(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    env.auth.app.state.sensor_proofs = None
    assert detail(env)["credential_status"] == "key_unavailable"
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
        ).status_code
        == 503
    )
    env.auth.app.state.sensor_proofs = SensorProofs(secrets.token_hex(32))
    assert detail(env)["credential_status"] == "rotation_required"
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
        ).status_code
        == 401
    )
    reissued = env.auth.client.post(
        f"/api/v1/sensors/{env.sensor['id']}/rotate-token",
        headers=mutation_headers(env.info),
        json={"version": 1, "rationale": "Synthetic server key rotation"},
    )
    assert (
        reissued.status_code == 200 and reissued.json()["sensor"]["credential_status"] == "active"
    )
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat",
            headers=bearer(env, reissued.json()["token"]),
            json=heartbeat_body(),
        ).status_code
        == 200
    )


def test_concurrent_rotations_have_one_new_credential_and_audit(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env

    def rotate(_: int):
        return env.auth.client.post(
            f"/api/v1/sensors/{env.sensor['id']}/rotate-token",
            headers=mutation_headers(env.info),
            json={"version": 1, "rationale": "Synthetic concurrent rotation"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(rotate, range(2)))
    assert sorted(response.status_code for response in results) == [200, 409]
    assert sum("token" in response.json() for response in results) == 1
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).valid
        assert (
            session.scalar(
                select(func.count())
                .select_from(SensorCredential)
                .where(
                    SensorCredential.tenant_id == env.auth.scope.tenant_id,
                    SensorCredential.sensor_id == UUID(env.sensor["id"]),
                )
            )
            == 2
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(
                    AuditEvent.tenant_id == env.auth.scope.tenant_id,
                    AuditEvent.action == "sensor.token_rotated",
                )
            )
            == 1
        )


@pytest.mark.parametrize("same_key", [True, False])
def test_concurrent_heartbeat_receipts_serialize_without_lost_updates(
    sensor_env: SensorEnvironment, same_key: bool
) -> None:
    env = sensor_env
    shared = heartbeat_body()

    def send(_: int):
        return env.auth.client.post(
            "/api/v1/sensor/heartbeat",
            headers=bearer(env),
            json=shared if same_key else heartbeat_body(),
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(send, range(4)))
    assert all(response.status_code == 200 for response in results)
    assert sum(response.json()["outcome"] == "accepted" for response in results) == (
        1 if same_key else 4
    )
    assert detail(env)["heartbeat_sequence"] == (1 if same_key else 4)


def test_shared_heartbeat_budget_survives_app_instances_and_resets(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    payload = heartbeat_body()
    second_app = create_app(env.auth.settings, engine=env.auth.engine)
    second_app.state.auth.clock = env.auth.clock
    with TestClient(second_app) as second:
        for index in range(60):
            client = env.auth.client if index < 30 else second
            assert (
                client.post(
                    "/api/v1/sensor/heartbeat", headers=bearer(env), json=payload
                ).status_code
                == 200
            )
        limited = second.post("/api/v1/sensor/heartbeat", headers=bearer(env), json=payload)
        assert limited.status_code == 429 and limited.headers["retry-after"] == "60"
        env.auth.clock.now += timedelta(seconds=60)
        assert (
            second.post(
                "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
            ).status_code
            == 200
        )


@pytest.mark.parametrize("operation", ["create", "rename", "rotate", "revoke", "heartbeat"])
def test_commit_failure_returns_no_token_or_success_and_rolls_back_all_sensor_state(
    sensor_env: SensorEnvironment,
    operation: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    env = sensor_env
    with transaction(env.auth.engine) as session:
        before = verify_chain(session, env.auth.scope).checked_count
        counts = [
            session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.tenant_id == env.auth.scope.tenant_id)
            )
            for model in [Sensor, SensorCredential, SensorHeartbeat]
        ]

    def fail_commit(session):
        raise RuntimeError("sensitive-commit-sentinel")

    factory = env.auth.app.state.session_factory
    event.listen(factory, "before_commit", fail_commit)
    try:
        if operation == "heartbeat":
            response = env.auth.client.post(
                "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
            )
        else:
            method, path, payload = operations(env)[
                {"create": 2, "rename": 3, "rotate": 4, "revoke": 5}[operation]
            ]
            response = env.auth.client.request(
                method, path, json=payload, headers=mutation_headers(env.info)
            )
    finally:
        event.remove(factory, "before_commit", fail_commit)
    assert (
        response.status_code == 500
        and "token" not in response.json()
        and "set-cookie" not in response.headers
    )
    combined = response.text + caplog.text
    assert (
        "mgs1." not in combined
        and env.token not in combined
        and "sensitive-commit-sentinel" not in combined
    )
    with transaction(env.auth.engine) as session:
        assert verify_chain(session, env.auth.scope).checked_count == before
        assert counts == [
            session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.tenant_id == env.auth.scope.tenant_id)
            )
            for model in [Sensor, SensorCredential, SensorHeartbeat]
        ]
    assert detail(env) == env.sensor


def test_same_heartbeat_key_is_scoped_by_bearer_identity_across_tenants(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    env.auth.client.cookies.clear()
    info = signin(env.auth, "foreign", tenant="lab-b")
    headers = mutation_headers(info)
    segment = env.auth.client.post(
        "/api/v1/capture-segments",
        headers=headers,
        json={
            "slug": "foreign-fixture-a",
            "name": "Fictional",
            "capture_scope": "Synthetic foreign fixture only",
        },
    )
    assert segment.status_code == 201
    other = env.auth.client.post(
        "/api/v1/sensors",
        headers=headers,
        json=sensor_body(env, capture_segment_id=segment.json()["id"]),
    )
    assert other.status_code == 201
    payload = heartbeat_body()
    # The foreign browser cookie grants no authority to this machine endpoint.
    a = env.auth.client.post("/api/v1/sensor/heartbeat", headers=bearer(env), json=payload)
    b = env.auth.client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(env, other.json()["token"]), json=payload
    )
    assert a.status_code == b.status_code == 200
    assert a.json()["outcome"] == b.json()["outcome"] == "accepted"
    assert (
        a.json()["sensor_id"] == env.sensor["id"]
        and b.json()["sensor_id"] == other.json()["sensor"]["id"]
    )
    assert env.auth.client.get(f"/api/v1/sensors/{env.sensor['id']}").status_code == 404


def test_heartbeat_and_revocation_race_has_a_valid_serial_order(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env

    def action(name: str):
        if name == "heartbeat":
            return env.auth.client.post(
                "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
            )
        return env.auth.client.post(
            f"/api/v1/sensors/{env.sensor['id']}/revoke-token",
            headers=mutation_headers(env.info),
            json={"version": 1, "rationale": "Synthetic concurrent revocation"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        heartbeat_result, revoke_result = list(pool.map(action, ["heartbeat", "revoke"]))
    assert heartbeat_result.status_code in {200, 401} and revoke_result.status_code == 200
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body()
        ).status_code
        == 401
    )
    current = detail(env)
    assert current["credential_status"] == "revoked"
    assert current["heartbeat_sequence"] == (1 if heartbeat_result.status_code == 200 else 0)


def test_registry_name_page_and_body_boundaries_preserve_immutable_capture_binding(
    sensor_env: SensorEnvironment,
) -> None:
    env = sensor_env
    path = f"/api/v1/sensors/{env.sensor['id']}"
    headers = mutation_headers(env.info)
    response = env.auth.client.patch(
        path, headers=headers, json={"version": 1, "name": "<untrusted> fictional sensor"}
    )
    assert response.status_code == 200 and response.json()["version"] == 2
    assert response.json()["capture_segment_id"] == env.segment["id"]
    assert (
        env.auth.client.patch(
            path, headers=headers, json={"version": 2, "name": "Fictional", "capture_mode": "live"}
        ).status_code
        == 422
    )
    assert (
        env.auth.client.post("/api/v1/sensors", headers=headers, json=sensor_body(env)).status_code
        == 409
    )
    for limit in [0, 101]:
        assert env.auth.client.get("/api/v1/sensors", params={"limit": limit}).status_code == 422
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat",
            headers={**bearer(env), "Content-Type": "application/json"},
            content=b"x" * 4097,
        ).status_code
        == 413
    )
    assert (
        env.auth.client.post(
            "/api/v1/sensor/heartbeat",
            headers=bearer(env),
            json=heartbeat_body(payload="untrusted-sentinel"),
        ).status_code
        == 422
    )
