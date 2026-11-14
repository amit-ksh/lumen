import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.models import AuthRateBucket, BrowserSession, User
from mediguard_api.db import transaction
from mediguard_api.main import create_app
from sqlalchemy import event, func, select, update

from tests.integration.auth_support import COOKIE, ORIGIN, AuthEnvironment, mutation_headers, signin

pytestmark = pytest.mark.postgres


def test_MG020_login_me_logout_hash_only_and_audit(auth_env: AuthEnvironment) -> None:
    env = auth_env
    info = signin(env)
    token = env.client.cookies[COOKIE]
    assert info["user"]["tenant_id"] == str(env.scope.tenant_id)
    assert "password_hash" not in info["user"]
    assert env.encoded not in str(info) and token not in str(info)
    response = env.client.get(
        "/api/v1/auth/me",
        params={"tenant_id": str(env.foreign_scope.tenant_id)},
        headers={"X-Request-ID": "untrusted-value"},
    )
    assert response.json() == info
    assert response.headers["cache-control"] == "no-store"
    assert UUID(response.headers["x-request-id"])
    assert response.headers["x-content-type-options"] == "nosniff"
    with transaction(env.engine) as session:
        record = session.scalar(
            select(BrowserSession).where(
                BrowserSession.tenant_id == env.scope.tenant_id,
                BrowserSession.user_id == env.ids["admin"],
            )
        )
        assert record.token_hash != token
        assert record.token_hash == env.app.state.auth.proofs.stored_hash(token)
        assert verify_chain(session, env.scope).valid
    assert env.client.post("/api/v1/auth/logout", headers=mutation_headers(info)).status_code == 200
    assert env.client.get("/api/v1/auth/me").status_code == 401
    old = env.client.get("/api/v1/auth/me", headers={"Cookie": f"{COOKIE}={token}"})
    assert old.status_code == 401


def test_successful_login_upgrades_legacy_hash_with_atomic_audit(auth_env: AuthEnvironment) -> None:
    env = auth_env
    legacy = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash(env.passphrase)
    with transaction(env.engine) as session:
        session.execute(
            update(User)
            .where(User.tenant_id == env.scope.tenant_id, User.id == env.ids["admin"])
            .values(password_hash=legacy)
        )
    signin(env)
    with transaction(env.engine) as session:
        user = session.scalar(
            select(User).where(User.tenant_id == env.scope.tenant_id, User.id == env.ids["admin"])
        )
        assert user.password_hash != legacy
        assert not env.app.state.auth.passwords.needs_rehash(user.password_hash)
        changes = list(
            session.scalars(
                select(AuditEvent).where(
                    AuditEvent.tenant_id == env.scope.tenant_id,
                    AuditEvent.action == "user.updated",
                    AuditEvent.resource_id == env.ids["admin"],
                )
            )
        )
        assert len(changes) == 1 and changes[0].details["fields_changed"] == ["password_hash"]
        assert verify_chain(session, env.scope).valid


def test_session_rotation_revokes_old_proofs_and_retains_absolute_expiry(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    first = signin(env)
    old = env.client.cookies[COOKIE]
    env.clock.now += timedelta(seconds=10)
    response = env.client.post("/api/v1/auth/rotate-session", headers=mutation_headers(first))
    assert response.status_code == 200
    second = response.json()
    assert second["expires_at"] == first["expires_at"]
    assert second["csrf_token"] != first["csrf_token"]
    new = env.client.cookies[COOKIE]
    assert new != old
    with TestClient(env.app) as separate:
        assert (
            separate.get("/api/v1/auth/me", headers={"Cookie": f"{COOKIE}={old}"}).status_code
            == 401
        )
    assert (
        env.client.post("/api/v1/auth/logout", headers=mutation_headers(first)).status_code == 403
    )
    assert (
        env.client.post("/api/v1/auth/logout", headers=mutation_headers(second)).status_code == 200
    )


@pytest.mark.parametrize("state", ["expired", "revoked", "inactive", "version"])
def test_stale_session_authority_is_rejected(auth_env: AuthEnvironment, state: str) -> None:
    env = auth_env
    signin(env)
    if state == "expired":
        env.clock.now += timedelta(seconds=1800)
    else:
        with transaction(env.engine) as session:
            if state == "revoked":
                session.execute(
                    update(BrowserSession)
                    .where(
                        BrowserSession.tenant_id == env.scope.tenant_id,
                        BrowserSession.user_id == env.ids["admin"],
                    )
                    .values(revoked_at=env.clock())
                )
            else:
                session.execute(
                    update(User)
                    .where(User.tenant_id == env.scope.tenant_id, User.id == env.ids["admin"])
                    .values(**({"active": False} if state == "inactive" else {"version": 2}))
                )
    assert env.client.get("/api/v1/auth/me").status_code == 401


def test_invalid_credentials_share_safe_failure_and_denials_are_audited(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    errors = []
    for tenant_slug, username in [("lab-a", "admin"), ("lab-a", "absent"), ("absent", "admin")]:
        response = env.client.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN},
            json={
                "tenant_slug": tenant_slug,
                "username": username,
                # pragma: allowlist nextline secret -- synthetic invalid credential
                "password": "fictional-wrong-value",
            },
        )
        assert response.status_code == 401
        errors.append(response.json()["error"])
    assert errors[0] == errors[1] == errors[2]
    with transaction(env.engine) as session:
        denied = list(
            session.scalars(
                select(AuditEvent).where(
                    AuditEvent.tenant_id == env.scope.tenant_id, AuditEvent.action == "auth.login"
                )
            )
        )
        assert len(denied) == 2
        assert all(row.details["outcome"] == "denied" for row in denied)
        assert verify_chain(session, env.scope).valid


@pytest.mark.parametrize("origin", [None, "null", "https://untrusted.invalid"])
def test_login_origin_required(auth_env: AuthEnvironment, origin: str | None) -> None:
    env = auth_env
    response = env.client.post(
        "/api/v1/auth/login",
        headers={"Origin": origin} if origin else {},
        json={"tenant_slug": "lab-a", "username": "admin", "password": env.passphrase},
    )
    assert response.status_code == 403
    assert COOKIE not in env.client.cookies


@pytest.mark.parametrize("change", ["missing_origin", "wrong_origin", "missing_csrf", "wrong_csrf"])
def test_TH014_cookie_mutations_require_origin_and_session_csrf(
    auth_env: AuthEnvironment,
    change: str,
) -> None:
    env = auth_env
    info = signin(env)
    headers = mutation_headers(info)
    if change == "missing_origin":
        headers.pop("Origin")
    if change == "wrong_origin":
        headers["Origin"] = "https://untrusted.invalid"
    if change == "missing_csrf":
        headers.pop("X-CSRF-Token")
    if change == "wrong_csrf":
        headers["X-CSRF-Token"] = "untrusted-sentinel"
    assert env.client.post("/api/v1/auth/logout", headers=headers).status_code == 403
    assert env.client.get("/api/v1/auth/me").status_code == 200


@pytest.mark.parametrize("role,status", [("admin", 200), ("analyst", 403), ("viewer", 403)])
def test_MG021_role_matrix_on_real_user_endpoints(
    auth_env: AuthEnvironment, role: str, status: int
) -> None:
    env = auth_env
    info = signin(env, role)
    assert env.client.get("/api/v1/users").status_code == status
    created = env.client.post(
        "/api/v1/users",
        headers=mutation_headers(info),
        json={
            "username": "new-viewer",
            "display_name": "Fictional new viewer",
            "role": "viewer",
            "password": secrets.token_urlsafe(20),
        },
    )
    assert created.status_code == (201 if role == "admin" else 403)


def test_FR019_user_object_and_body_tenant_isolation(auth_env: AuthEnvironment) -> None:
    env = auth_env
    info = signin(env)
    foreign = str(env.ids["foreign"])
    assert env.client.get(f"/api/v1/users/{foreign}").status_code == 404
    assert (
        env.client.patch(
            f"/api/v1/users/{foreign}",
            headers=mutation_headers(info),
            json={"version": 1, "active": False},
        ).status_code
        == 404
    )
    assert (
        env.client.post(
            f"/api/v1/users/{foreign}/revoke-sessions", headers=mutation_headers(info)
        ).status_code
        == 404
    )
    spoof = env.client.post(
        "/api/v1/users",
        headers=mutation_headers(info),
        json={
            "username": "spoofed",
            "display_name": "Fictional",
            "role": "viewer",
            "password": secrets.token_urlsafe(20),
            "tenant_id": str(env.foreign_scope.tenant_id),
        },
    )
    assert spoof.status_code == 422
    assert env.client.get(f"/api/v1/users/{env.ids['analyst']}").json()["tenant_id"] == str(
        env.scope.tenant_id
    )
    page = env.client.get("/api/v1/users", params={"limit": 1}).json()
    next_page = env.client.get(
        "/api/v1/users", params={"limit": 1, "after": page["next_cursor"]}
    ).json()
    assert page["items"][0]["id"] != next_page["items"][0]["id"]
    assert all(
        row["tenant_id"] == str(env.scope.tenant_id) for row in page["items"] + next_page["items"]
    )
    assert env.client.get("/api/v1/users", params={"limit": 101}).status_code == 422


@pytest.mark.parametrize("patch", [{"active": False}, {"role": "viewer"}])
def test_last_active_admin_cannot_be_removed(auth_env: AuthEnvironment, patch: dict) -> None:
    env = auth_env
    info = signin(env)
    response = env.client.patch(
        f"/api/v1/users/{env.ids['admin']}",
        headers=mutation_headers(info),
        json={"version": 1, **patch},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "last_admin_required"
    assert env.client.get("/api/v1/auth/me").json()["user"]["role"] == "admin"


def test_access_change_and_explicit_revocation_invalidate_sessions(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    admin = signin(env)
    with TestClient(env.app) as analyst:
        signin(env, "analyst", client=analyst)
        response = env.client.patch(
            f"/api/v1/users/{env.ids['analyst']}",
            headers=mutation_headers(admin),
            json={"version": 1, "role": "viewer"},
        )
        assert response.status_code == 200
        assert response.json()["version"] == 2
        assert analyst.get("/api/v1/auth/me").status_code == 401
        signin(env, "analyst", client=analyst)
        assert analyst.get("/api/v1/auth/me").json()["user"]["role"] == "viewer"
        assert (
            env.client.post(
                f"/api/v1/users/{env.ids['analyst']}/revoke-sessions",
                headers=mutation_headers(admin),
            ).status_code
            == 200
        )
        assert analyst.get("/api/v1/auth/me").status_code == 401


def test_concurrent_user_version_changes_have_one_winner(auth_env: AuthEnvironment) -> None:
    env = auth_env
    admin = signin(env)

    def patch(role: str) -> int:
        return env.client.patch(
            f"/api/v1/users/{env.ids['analyst']}",
            headers=mutation_headers(admin),
            json={"version": 1, "role": role},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(patch, ["viewer", "admin"])) == [200, 409]


def test_login_budgets_persist_across_instances_and_reset_at_window(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    for _ in range(5):
        assert (
            env.client.post(
                "/api/v1/auth/login",
                headers={"Origin": ORIGIN},
                json={
                    "tenant_slug": "lab-a",
                    "username": "admin",
                    # pragma: allowlist nextline secret -- synthetic invalid credential
                    "password": "fictional-wrong",
                },
            ).status_code
            == 401
        )
    second_app = create_app(env.settings, engine=env.engine)
    second_app.state.auth.clock = env.clock
    with TestClient(second_app) as second:
        limited = second.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN},
            json={"tenant_slug": "lab-a", "username": "admin", "password": env.passphrase},
        )
        assert limited.status_code == 429
        assert limited.headers["retry-after"] == "60"
        env.clock.now += timedelta(seconds=60)
        signin(env, client=second)
    with transaction(env.engine) as session:
        keys = list(session.scalars(select(AuthRateBucket.key_hash)))
        assert all(len(key) == 64 and "admin" not in key for key in keys)


@pytest.mark.parametrize("operation", ["login", "create_user"])
def test_commit_failure_never_returns_success_or_cookie_and_rolls_back(
    auth_env: AuthEnvironment,
    operation: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    env = auth_env
    info = signin(env) if operation == "create_user" else None
    with transaction(env.engine) as session:
        before = verify_chain(session, env.scope).checked_count

    def fail_commit(session):
        raise RuntimeError("sensitive-commit-sentinel")

    factory = env.app.state.session_factory
    event.listen(factory, "before_commit", fail_commit)
    try:
        if operation == "login":
            response = env.client.post(
                "/api/v1/auth/login",
                headers={"Origin": ORIGIN},
                json={"tenant_slug": "lab-a", "username": "admin", "password": env.passphrase},
            )
        else:
            response = env.client.post(
                "/api/v1/users",
                headers=mutation_headers(info),
                json={
                    "username": "rollback-user",
                    "display_name": "Fictional",
                    "role": "viewer",
                    "password": secrets.token_urlsafe(20),
                },
            )
    finally:
        event.remove(factory, "before_commit", fail_commit)
    assert response.status_code == 500
    assert "set-cookie" not in response.headers
    assert "sensitive-commit-sentinel" not in response.text + caplog.text
    assert env.passphrase not in response.text + caplog.text
    with transaction(env.engine) as session:
        assert verify_chain(session, env.scope).checked_count == before
        assert (
            session.scalar(
                select(func.count())
                .select_from(User)
                .where(User.tenant_id == env.scope.tenant_id, User.username == "rollback-user")
            )
            == 0
        )
        if operation == "login":
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(BrowserSession)
                    .where(BrowserSession.tenant_id == env.scope.tenant_id)
                )
                == 0
            )


def test_setup_account_retry_after_known_rate_rejection_cannot_duplicate_a_user(
    auth_env: AuthEnvironment,
) -> None:
    env = auth_env
    headers = mutation_headers(signin(env))

    def body(index: int) -> dict:
        return {
            "username": f"setup-window-{index}",
            "display_name": "Fictional setup window",
            "role": "viewer",
            "password": env.passphrase,
        }

    for index in range(30):
        assert (
            env.client.post("/api/v1/users", headers=headers, json=body(index)).status_code == 201
        )
    rejected = env.client.post("/api/v1/users", headers=headers, json=body(30))
    assert rejected.status_code == 429
    assert rejected.headers["retry-after"] == "60"
    assert rejected.json()["error"]["code"] == "rate_limited"
    with transaction(env.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(User)
                .where(User.tenant_id == env.scope.tenant_id, User.username.like("setup-window-%"))
            )
            == 30
        )
        assert (
            session.scalar(
                select(User.id).where(
                    User.tenant_id == env.scope.tenant_id, User.username == "setup-window-30"
                )
            )
            is None
        )
        assert verify_chain(session, env.scope).valid
    env.clock.now += timedelta(seconds=60)
    accepted = env.client.post("/api/v1/users", headers=headers, json=body(30))
    assert accepted.status_code == 201
    with transaction(env.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(User)
                .where(User.tenant_id == env.scope.tenant_id, User.username.like("setup-window-%"))
            )
            == 31
        )
        assert verify_chain(session, env.scope).valid
