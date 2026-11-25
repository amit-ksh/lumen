"""Real HTTP authorization, corruption, rate and deadline boundaries for audit reads."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from time import monotonic, sleep
from uuid import uuid4

import pytest
from mediguard_api.audit.models import AuditEvent, AuditHead
from mediguard_api.audit.service import AuditActor, append_audit
from mediguard_api.auth.models import AuthRateBucket, BrowserSession, Role, User
from mediguard_api.db import transaction
from sqlalchemy import delete, event, select, text, update

from tests.integration.auth_support import AuthEnvironment, signin

pytestmark = pytest.mark.postgres
PREVIEW = "/audit/epoch-preview?retention_days=30"


@pytest.mark.parametrize("role", [None, "viewer", "analyst"])
def test_audit_routes_require_current_admin(auth_env: AuthEnvironment, role: str | None) -> None:
    env = auth_env
    if role:
        signin(env, role)
    for path in ["/audit-events", "/audit-events/" + str(uuid4()), "/audit/verify", PREVIEW]:
        response = env.client.get("/api/v1" + path)
        assert response.status_code == (403 if role else 401)
        assert response.headers["cache-control"] == "no-store"


def test_revoked_admin_cannot_use_audit_routes_or_an_old_cursor(auth_env: AuthEnvironment) -> None:
    env = auth_env
    signin(env)
    cursor = env.client.get("/api/v1/audit-events", params={"limit": 1}).json()["next_cursor"]
    with transaction(env.engine) as session:
        session.execute(
            update(BrowserSession)
            .where(BrowserSession.tenant_id == env.scope.tenant_id)
            .values(revoked_at=env.clock())
        )
    for path in [
        "/audit-events?after=" + cursor,
        "/audit-events/" + str(uuid4()),
        "/audit/verify",
        PREVIEW,
    ]:
        assert env.client.get("/api/v1" + path).status_code == 401


def test_foreign_ids_filters_and_cursors_never_cross_tenants(auth_env: AuthEnvironment) -> None:
    env = auth_env
    signin(env)
    owned = env.client.get("/api/v1/audit-events", params={"limit": 1}).json()
    with transaction(env.engine) as session:
        foreign = session.scalar(
            select(AuditEvent).where(AuditEvent.tenant_id == env.foreign_scope.tenant_id)
        )
        foreign_id, foreign_resource = foreign.id, foreign.resource_id
    for identifier in [foreign_id, uuid4()]:
        result = env.client.get("/api/v1/audit-events/" + str(identifier))
        assert (
            result.status_code == 404 and result.json()["error"]["code"] == "audit_event_not_found"
        )
    for query in [{"resource_id": str(foreign_resource)}, {"actor_id": str(env.ids["foreign"])}]:
        result = env.client.get("/api/v1/audit-events", params=query)
        assert result.status_code == 200 and result.json() == {"items": [], "next_cursor": None}
    signin(env, "foreign", tenant="lab-b")
    response = env.client.get("/api/v1/audit-events", params={"after": owned["next_cursor"]})
    assert response.status_code == 422 and response.json()["error"]["code"] == "invalid_cursor"
    rows = env.client.get("/api/v1/audit-events").json()["items"]
    assert all(row["tenant_id"] == str(env.foreign_scope.tenant_id) for row in rows)
    assert env.client.get("/api/v1/audit-events/" + owned["items"][0]["id"]).status_code == 404
    assert env.client.get("/api/v1/audit/verify").json()["tenant_id"] == str(
        env.foreign_scope.tenant_id
    )


def test_pages_filters_and_cursor_binding_survive_new_appends(auth_env: AuthEnvironment) -> None:
    env = auth_env
    signin(env)
    first = env.client.get("/api/v1/audit-events", params={"limit": 2}).json()
    seen = list(first["items"])
    with transaction(env.engine) as session:
        appended = append_audit(
            session,
            env.scope,
            actor=AuditActor(actor_type="system"),
            action="user.updated",
            resource_type="user",
            resource_id=uuid4(),
            request_id=uuid4(),
        ).id
    cursor = first["next_cursor"]
    while cursor:
        response = env.client.get("/api/v1/audit-events", params={"limit": 1, "after": cursor})
        assert response.status_code == 200
        page = response.json()
        seen.extend(page["items"])
        cursor = page["next_cursor"]
    assert len({row["id"] for row in seen}) == len(seen)
    assert str(appended) not in {row["id"] for row in seen}
    assert [int(row["sequence"]) for row in seen] == list(range(int(seen[0]["sequence"]), 0, -1))
    for query in [
        {"action": "auth.login"},
        {"resource_type": "session"},
        {"actor_id": str(env.ids["admin"])},
        {"resource_id": seen[0]["resource_id"]},
    ]:
        response = env.client.get("/api/v1/audit-events", params=query)
        assert response.status_code == 200 and response.json()["items"]
        for name, value in query.items():
            assert all(row[name] == value for row in response.json()["items"])
        wrong = env.client.get(
            "/api/v1/audit-events", params={**query, "after": first["next_cursor"]}
        )
        assert wrong.status_code == 422 and wrong.json()["error"]["code"] == "invalid_cursor"
    token = first["next_cursor"]
    altered = token[:-1] + ("1" if token[-1] != "1" else "2")
    assert env.client.get("/api/v1/audit-events", params={"after": altered}).status_code == 422
    with transaction(env.engine) as session:
        session.execute(
            update(User)
            .where(User.tenant_id == env.scope.tenant_id, User.id == env.ids["analyst"])
            .values(role=Role.ADMIN)
        )
    signin(env, "analyst")
    assert (
        env.client.get("/api/v1/audit-events", params={"after": first["next_cursor"]}).status_code
        == 422
    )


@pytest.mark.parametrize(
    "path,query",
    [
        ("/audit-events", "limit=0"),
        ("/audit-events", "limit=101"),
        ("/audit-events", "limit=1.0"),
        ("/audit-events", "limit=1&limit=2"),
        ("/audit-events", "tenant_id=untrusted-routing-value"),
        ("/audit-events", "action=untrusted-routing-value"),
        ("/audit-events", "actor_id=untrusted-routing-value"),
        ("/audit-events", "resource_type=untrusted-routing-value"),
        ("/audit-events", "after=untrusted-routing-value"),
        ("/audit/verify", "max_entries=0"),
        ("/audit/verify", "max_entries=10001"),
        ("/audit/verify", "max_entries=1e3"),
        ("/audit/verify", "max_entries=1&max_entries=2"),
        ("/audit/verify", "tenant_id=untrusted-routing-value"),
        ("/audit/epoch-preview", ""),
        ("/audit/epoch-preview", "retention_days=0"),
        ("/audit/epoch-preview", "retention_days=3651"),
        ("/audit/epoch-preview", "retention_days=1.0"),
        ("/audit/epoch-preview", "retention_days=1&retention_days=2"),
        ("/audit/epoch-preview", "retention_days=1&max_entries=10001"),
        ("/audit/epoch-preview", "retention_days=1&max_entries=1&max_entries=2"),
        ("/audit/epoch-preview", "retention_days=1&tenant_id=untrusted-routing-value"),
    ],
)
def test_audit_query_validation_never_echoes_inputs(
    auth_env: AuthEnvironment,
    path: str,
    query: str,
) -> None:
    signin(auth_env)
    response = auth_env.client.get("/api/v1" + path + "?" + query)
    assert response.status_code == 422
    assert "untrusted-routing-value" not in response.text
    assert set(response.json()) == {"request_id", "error"}
    assert response.json()["error"]["code"] == "invalid_request"


@pytest.mark.parametrize(
    "tamper,code",
    [
        ("metadata", "hash_mismatch"),
        ("gap", "sequence_gap"),
        ("tail", "head_mismatch"),
        ("head", "head_mismatch"),
    ],
)
def test_actual_history_corruption_is_invalid_not_verified_or_repaired(
    auth_env: AuthEnvironment,
    tamper: str,
    code: str,
) -> None:
    env = auth_env
    signin(env)
    with transaction(env.engine) as session:
        head = session.get(AuditHead, env.scope.tenant_id)
        count = head.last_sequence
        owned = AuditEvent.tenant_id == env.scope.tenant_id
        if tamper == "metadata":
            session.execute(
                update(AuditEvent)
                .where(owned, AuditEvent.sequence == 1)
                .values(
                    details={
                        "outcome": "denied",
                        "fields_changed": [],
                        "reason_code": "synthetic_test",
                    }
                )
            )
        elif tamper in {"gap", "tail"}:
            session.execute(
                delete(AuditEvent).where(
                    owned, AuditEvent.sequence == (2 if tamper == "gap" else count)
                )
            )
        else:
            head.last_hash = "f" * 64
    response = env.client.get("/api/v1/audit/verify")
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "invalid" and result["failure_code"] == code
    assert result["checked_count"] < count or tamper == "head"
    assert result["head_sequence"] is not None and result["head_hash"] is not None
    signin(env, "foreign", tenant="lab-b")
    assert env.client.get("/api/v1/audit/verify").json()["status"] == "verified"


def test_missing_head_preserves_unavailable_authorization(auth_env: AuthEnvironment) -> None:
    env = auth_env
    signin(env)
    with transaction(env.engine) as session:
        session.execute(delete(AuditHead).where(AuditHead.tenant_id == env.scope.tenant_id))
    for path in ["/audit/verify", "/audit-events", "/audit-events/" + str(uuid4())]:
        response = env.client.get("/api/v1" + path)
        assert response.status_code == 503 and response.json()["error"]["code"] == "unavailable"


def test_consistent_privileged_rewrite_has_only_local_assurance(auth_env: AuthEnvironment) -> None:
    env = auth_env
    signin(env)
    with transaction(env.engine) as session:
        session.execute(delete(AuditEvent).where(AuditEvent.tenant_id == env.scope.tenant_id))
        head = session.get(AuditHead, env.scope.tenant_id)
        head.last_sequence, head.last_hash = 0, "0" * 64
    response = env.client.get("/api/v1/audit/verify")
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "verified" and result["checked_count"] == 0
    assert result["head_sequence"] == "0" and result["assurance"] == "local_chain_only"


def test_verification_limit_is_explicitly_incomplete_and_bigints_are_exact(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    signin(env)
    limited = env.client.get("/api/v1/audit/verify", params={"max_entries": 1})
    assert limited.status_code == 200
    assert limited.json()["status"] == "incomplete"
    assert limited.json()["failure_code"] == "verification_limit"
    assert limited.json()["checked_count"] == 0 and limited.json()["max_entries"] == 1
    large = 2**53 + 17
    with transaction(env.engine) as session:
        head = session.get(AuditHead, env.scope.tenant_id)
        session.execute(
            update(AuditEvent)
            .where(
                AuditEvent.tenant_id == env.scope.tenant_id,
                AuditEvent.sequence == head.last_sequence,
            )
            .values(sequence=large)
        )
        head.last_sequence = large
    page = env.client.get("/api/v1/audit-events", params={"limit": 1}).json()
    assert page["items"][0]["sequence"] == str(large)
    assert (
        env.client.get("/api/v1/audit-events", params={"after": page["next_cursor"]}).status_code
        == 200
    )
    result = env.client.get("/api/v1/audit/verify").json()
    assert result["status"] == "incomplete" and result["head_sequence"] == str(large)
    assert result["checked_count"] == 0


@pytest.mark.parametrize(
    "metadata",
    [
        {"raw_request": "untrusted-private-metadata"},
        {"outcome": "success"},
        {
            "outcome": "untrusted-private-metadata",
            "fields_changed": [],
            "reason_code": "synthetic_test",
        },
        {"outcome": "success", "fields_changed": ["active"] * 17, "reason_code": "synthetic_test"},
        {"outcome": "success", "fields_changed": [], "reason_code": "untrusted-private-metadata"},
    ],
)
def test_malformed_projection_is_unavailable_without_echo(
    auth_env: AuthEnvironment, metadata: dict
) -> None:
    env = auth_env
    signin(env)
    with transaction(env.engine) as session:
        row = session.scalar(
            select(AuditEvent)
            .where(AuditEvent.tenant_id == env.scope.tenant_id)
            .order_by(AuditEvent.sequence.desc())
        )
        identifier = row.id
        row.details = metadata
    for path in ["/audit-events", "/audit-events/" + str(identifier)]:
        response = env.client.get("/api/v1" + path)
        assert (
            response.status_code == 503 and response.json()["error"]["code"] == "audit_unavailable"
        )
        assert (
            "untrusted-private-metadata" not in response.text and "raw_request" not in response.text
        )
    assert env.client.get("/api/v1/audit/verify").json()["status"] == "invalid"


def test_verification_budget_is_committed_and_resets_normally(auth_env: AuthEnvironment) -> None:
    env = auth_env
    signin(env)
    for _ in range(6):
        assert env.client.get("/api/v1/audit/verify").status_code == 200
    limited = env.client.get("/api/v1" + PREVIEW)
    assert limited.status_code == 429 and limited.headers["retry-after"] == "60"
    assert env.client.get("/api/v1/audit-events").status_code == 200
    env.clock.now += timedelta(seconds=61)
    assert env.client.get("/api/v1/audit/verify").status_code == 200


@pytest.mark.parametrize("budget", ["shared-user", "shared-tenant", "verify-tenant"])
def test_shared_and_tenant_budget_fences(auth_env: AuthEnvironment, budget: str) -> None:
    env = auth_env
    signin(env)
    identity = str(env.scope.tenant_id) + ":" + str(env.ids["admin"])
    label, ceiling, path = {
        "shared-user": ("investigation-user:" + identity, 120, "/audit-events"),
        "shared-tenant": ("investigation-tenant:" + str(env.scope.tenant_id), 600, "/audit-events"),
        "verify-tenant": ("audit-verify-tenant:" + str(env.scope.tenant_id), 30, "/audit/verify"),
    }[budget]
    with transaction(env.engine) as session:
        session.add(
            AuthRateBucket(
                key_hash=env.app.state.auth.proofs.budget_key(label),
                window_start=env.clock(),
                attempts=ceiling,
                expires_at=env.clock() + timedelta(minutes=15),
            )
        )
    assert env.client.get("/api/v1" + path).status_code == 429


def test_exclusive_head_lock_fails_safely_within_the_sql_lock_deadline(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    signin(env)
    with transaction(env.engine) as session:
        session.scalar(
            select(AuditHead).where(AuditHead.tenant_id == env.scope.tenant_id).with_for_update()
        )
        started = monotonic()
        response = env.client.get("/api/v1/audit/verify")
        elapsed = monotonic() - started
        assert response.status_code == 503 and response.json()["error"]["code"] == "unavailable"
        assert elapsed < 3, "authorization waited beyond the read lock deadline"
        assert "SELECT" not in response.text and "lock" not in response.text
    assert env.client.get("/api/v1/audit/verify").json()["status"] == "verified"


def test_statement_timeout_is_unavailable_not_a_chain_failure(
    auth_env: AuthEnvironment,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = auth_env
    signin(env)

    def slow_verifier(session, scope, *, max_entries):
        session.execute(text("SELECT pg_sleep(4)"))
        raise AssertionError("statement timeout was not enforced")

    monkeypatch.setattr("mediguard_api.audit.reads.verify_chain", slow_verifier)
    response = env.client.get("/api/v1/audit/verify")
    assert response.status_code == 503 and response.json()["error"]["code"] == "unavailable"
    assert "pg_sleep" not in response.text


def test_concurrent_append_cannot_change_the_verified_locked_head(
    auth_env: AuthEnvironment,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mediguard_api.audit.service import verify_chain

    env = auth_env
    signin(env)
    verified, release, writing = Event(), Event(), Event()
    reader_pid = writer_pid = None

    def hold_verified(session, scope, *, max_entries):
        nonlocal reader_pid
        result = verify_chain(session, scope, max_entries=max_entries)
        reader_pid = session.connection().connection.driver_connection.info.backend_pid
        verified.set()
        assert release.wait(5)
        return result

    def append():
        with transaction(env.engine) as session:
            return append_audit(
                session,
                env.scope,
                actor=AuditActor(actor_type="system"),
                action="user.updated",
                resource_type="user",
                resource_id=uuid4(),
                request_id=uuid4(),
            ).sequence

    def observe(connection, cursor, statement, parameters, context, executemany):
        nonlocal writer_pid
        if "audit_heads" in statement and "FOR NO KEY UPDATE" in statement:
            writer_pid = connection.connection.driver_connection.info.backend_pid
            writing.set()

    monkeypatch.setattr("mediguard_api.audit.reads.verify_chain", hold_verified)
    event.listen(env.engine, "before_cursor_execute", observe)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            read = pool.submit(env.client.get, "/api/v1/audit/verify")
            assert verified.wait(5)
            write = pool.submit(append)
            try:
                assert writing.wait(5)
                deadline = monotonic() + 2
                with env.engine.connect() as probe:
                    while True:
                        blockers = probe.scalar(
                            text("SELECT pg_blocking_pids(:writer_pid)"), {"writer_pid": writer_pid}
                        )
                        if reader_pid in blockers:
                            break
                        assert monotonic() < deadline, "audit writer was not blocked by verifier"
                        sleep(0.01)
                assert not write.done()
            finally:
                release.set()
            response = read.result(timeout=5)
            appended = write.result(timeout=5)
        assert response.status_code == 200 and response.json()["status"] == "verified"
        assert int(response.json()["head_sequence"]) == appended - 1
        assert response.json()["checked_count"] == appended - 1
    finally:
        release.set()
        event.remove(env.engine, "before_cursor_execute", observe)


@pytest.mark.parametrize("method", ["post", "patch", "put", "delete"])
def test_audit_http_interface_never_rewrites_or_repairs_history(
    auth_env: AuthEnvironment, method: str
) -> None:
    signin(auth_env)
    for path in ["/audit-events", "/audit-events/" + str(uuid4()), "/audit/verify", PREVIEW]:
        assert auth_env.client.request(method, "/api/v1" + path).status_code == 405
