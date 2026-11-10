import base64
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from mediguard_api.auth.models import BrowserSession, User
from mediguard_api.auth.session_service import lock_tenant
from mediguard_api.db import transaction
from mediguard_api.main import create_app
from mediguard_api.settings import Settings
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError

from tests.integration.auth_support import (
    COOKIE,
    ORIGIN,
    AuthEnvironment,
    mutation_headers,
    signin,
)

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize(
    "payload,status",
    [
        # pragma: allowlist nextline secret -- synthetic duplicate-key fixture
        (b'{"password":"untrusted-sentinel","password":"other"}', 400),
        (b'{"password":NaN}', 400),
        (b'{"value":1e99999999999999999999}', 400),
        (b"\xff", 400),
        (
            b'{"tenant_slug":"lab-a","username":"admin","password":{"raw":"untrusted-sentinel"}}',
            422,
        ),
        (b'{"tenant_slug":"lab-a","username":"admin","password":"\\ud800"}', 422),
        (
            # pragma: allowlist nextline secret -- rejected synthetic extra field
            b'{"tenant_slug":"lab-a","username":"admin","password":"untrusted-sentinel","role":"admin"}',
            422,
        ),
        (b"x" * 4097, 413),
    ],
)
def test_invalid_auth_input_never_echoes_values(
    auth_env: AuthEnvironment, payload: bytes, status: int, caplog: pytest.LogCaptureFixture
) -> None:
    response = auth_env.client.post(
        "/api/v1/auth/login",
        headers={"Origin": ORIGIN, "Content-Type": "application/json"},
        content=payload,
    )
    assert response.status_code == status
    assert set(response.json()) == {"error", "request_id"}
    assert "untrusted-sentinel" not in response.text + caplog.text
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    assert "set-cookie" not in response.headers


def test_chunked_bounds_and_duplicate_header_cookie_guards(auth_env: AuthEnvironment) -> None:
    env = auth_env
    response = env.client.post(
        "/api/v1/auth/login",
        headers={"Origin": ORIGIN, "Content-Type": "application/json"},
        content=iter([b" " * 3000, b" " * 3000]),
    )
    assert response.status_code == 413
    for headers in [
        [("Origin", ORIGIN), ("Origin", ORIGIN)],
        [("Content-Length", "0"), ("Content-Length", "0")],
    ]:
        assert (
            env.client.post("/api/v1/auth/login", headers=headers, content=b"").status_code == 400
        )
    assert (
        env.client.get(
            "/api/v1/auth/me", headers={"Cookie": f"{COOKIE}=one; {COOKIE}=two"}
        ).status_code
        == 400
    )
    assert env.client.get("/api/v1/auth/me", headers={"Host": "testserver:bad"}).status_code == 400
    assert (
        env.client.get("/api/v1/auth/me", headers={"Host": "untrusted.invalid"}).status_code == 400
    )
    assert (
        env.client.get("/api/v1/auth/me", headers={"X-Untrusted": "x" * 17000}).status_code == 431
    )


def test_cookie_locator_tamper_fails_before_tenant_queries(auth_env: AuthEnvironment) -> None:
    env = auth_env
    signin(env)
    token = env.client.cookies[COOKIE]
    data = bytearray(base64.urlsafe_b64decode(token[3:]))
    data[:16] = env.foreign_scope.tenant_id.bytes
    tampered = "v1." + base64.urlsafe_b64encode(data).decode()
    statements = []

    def observe(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(env.engine, "before_cursor_execute", observe)
    try:
        response = env.client.get("/api/v1/auth/me", headers={"Cookie": f"{COOKIE}={tampered}"})
    finally:
        event.remove(env.engine, "before_cursor_execute", observe)
    assert response.status_code == 401
    assert statements == []
    # Even a correctly signed internal locator must match the actual tenant-scoped DB row/hash.
    locator = env.app.state.auth.proofs.locate(token)
    wrong = env.app.state.auth.proofs.issue(env.foreign_scope.tenant_id, locator.session_id)
    assert (
        env.client.get("/api/v1/auth/me", headers={"Cookie": f"{COOKIE}={wrong}"}).status_code
        == 401
    )


def test_session_count_bound_and_login_replaces_current_browser_session(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    first = signin(env)
    old = env.client.cookies[COOKIE]
    signin(env)
    with TestClient(env.app) as client:
        assert (
            client.get("/api/v1/auth/me", headers={"Cookie": f"{COOKIE}={old}"}).status_code == 401
        )
    assert (
        env.client.post("/api/v1/auth/logout", headers=mutation_headers(first)).status_code == 403
    )
    for index in range(5):
        env.client.cookies.clear()
        env.clock.now += timedelta(seconds=61 if index == 3 else 1)
        signin(env)
    with transaction(env.engine) as session:
        count = session.scalar(
            select(func.count())
            .select_from(BrowserSession)
            .where(
                BrowserSession.tenant_id == env.scope.tenant_id,
                BrowserSession.user_id == env.ids["admin"],
                BrowserSession.revoked_at.is_(None),
                BrowserSession.expires_at > env.clock(),
            )
        )
        assert count == 5


def test_deployed_secure_cookie_flags_and_http_rejection(auth_env: AuthEnvironment) -> None:
    env = auth_env
    settings = Settings(
        _env_file=None,
        app_env="production",
        web_origin="https://browser.test",
        api_allowed_hosts=["testserver"],
        session_cookie_secure=True,
        demo_mode=False,
        database_url="postgresql+psycopg://mediguard_test@127.0.0.1/mediguard_test",
        session_secret=secrets.token_hex(32),
        sensor_token_pepper=secrets.token_hex(32),
    )
    app = create_app(settings, engine=env.engine)
    app.state.auth.clock = env.clock
    payload = {"tenant_slug": "lab-a", "username": "admin", "password": env.passphrase}
    with TestClient(app, base_url="https://testserver") as client:
        response = client.post(
            "/api/v1/auth/login", headers={"Origin": settings.web_origin}, json=payload
        )
        assert response.status_code == 200
        cookie = response.headers["set-cookie"]
        assert cookie.startswith("__Host-mediguard_session=")
        assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=lax" in cookie
        assert "Path=/" in cookie and "Domain=" not in cookie
        assert client.get("/api/v1/auth/me").status_code == 200
    with TestClient(app, base_url="http://testserver") as client:
        assert (
            client.post(
                "/api/v1/auth/login", headers={"Origin": settings.web_origin}, json=payload
            ).status_code
            == 400
        )


def test_unknown_bearer_or_query_token_cannot_authenticate(auth_env: AuthEnvironment) -> None:
    env = auth_env
    signin(env)
    token = env.client.cookies[COOKIE]
    env.client.cookies.clear()
    assert (
        env.client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + token}).status_code
        == 401
    )
    assert env.client.get("/api/v1/auth/me", params={"session": token}).status_code == 401


def test_concurrent_requests_cannot_race_the_login_budget(auth_env: AuthEnvironment) -> None:
    env = auth_env

    def attempt(_: int) -> int:
        return env.client.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN},
            # pragma: allowlist nextline secret -- synthetic invalid credential
            json={"tenant_slug": "lab-a", "username": "admin", "password": "fictional-wrong-value"},
        ).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(attempt, range(8)))
    assert results.count(401) == 5 and results.count(429) == 3


def test_duplicate_user_conflict_and_password_never_leak(
    auth_env: AuthEnvironment, caplog: pytest.LogCaptureFixture
) -> None:
    env = auth_env
    info = signin(env)
    response = env.client.post(
        "/api/v1/users",
        headers=mutation_headers(info),
        json={
            "username": "admin",
            "display_name": "Fictional duplicate",
            "role": "admin",
            "password": env.passphrase,
        },
    )
    assert response.status_code == 409
    assert env.passphrase not in response.text + caplog.text
    assert env.encoded not in response.text + caplog.text
    with transaction(env.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(User)
                .where(User.tenant_id == env.scope.tenant_id, User.username == "admin")
            )
            == 1
        )


def test_openapi_uses_typed_auth_errors_and_write_only_password(auth_env: AuthEnvironment) -> None:
    schema = auth_env.client.get("/openapi.json").json()
    assert schema["components"]["schemas"]["LoginRequest"]["properties"]["password"]["writeOnly"]
    response = schema["paths"]["/api/v1/auth/login"]["post"]["responses"]["401"]
    assert response["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorEnvelope")


def test_session_foreign_user_fk_cannot_cross_tenant(auth_env: AuthEnvironment) -> None:
    env = auth_env
    signin(env)
    with transaction(env.engine) as session:
        original = session.scalar(
            select(BrowserSession).where(
                BrowserSession.tenant_id == env.scope.tenant_id,
                BrowserSession.user_id == env.ids["admin"],
            )
        )
        record_id = original.id
    from sqlalchemy import update

    with pytest.raises(IntegrityError), transaction(env.engine) as session:
        session.execute(
            update(BrowserSession)
            .where(BrowserSession.tenant_id == env.scope.tenant_id, BrowserSession.id == record_id)
            .values(user_id=env.ids["foreign"])
        )
    assert env.client.get("/api/v1/auth/me").json()["user"]["id"] == str(env.ids["admin"])


def test_protected_read_remains_blocked_by_nonkey_head_writer(auth_env: AuthEnvironment) -> None:
    env = auth_env
    signin(env)
    with transaction(env.engine) as session:
        with pytest.raises(ValueError, match="^tenant_lock_mode$"):
            lock_tenant(session, env.scope, write=True, key_only=True)
        lock_tenant(session, env.scope, write=True)
        response = env.client.get("/api/v1/auth/me")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "unavailable"
    assert env.client.get("/api/v1/auth/me").status_code == 200
