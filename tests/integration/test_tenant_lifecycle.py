"""Tenant lifecycle and operator plane (F5; ADR-0051). Local lab only."""

from uuid import uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from mediguard_api.audit.models import AuditEvent
from mediguard_api.audit.service import verify_chain
from mediguard_api.auth.models import BrowserSession, User
from mediguard_api.auth.passwords import Passwords
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.settings import Settings
from mediguard_api.tenancy import operator
from mediguard_api.tenancy.models import Tenant, TenantLifecycleEvent
from mediguard_api.tenancy.operator import OperatorError, onboard_tenant, run, validate_lab
from mediguard_api.tenancy.service import resume_tenant, suspend_tenant
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from tests.conftest import migration_config
from tests.integration.auth_support import ORIGIN, mutation_headers, signin
from tests.integration.sensor_support import bearer, heartbeat_body

pytestmark = pytest.mark.postgres
PROFILE = "/api/v1/tenant"


def suspend(env, slug="lab-a"):
    with transaction(env.engine) as session:
        return suspend_tenant(session, slug, env.clock(), uuid4())


def resume(env, slug="lab-a"):
    with transaction(env.engine) as session:
        return resume_tenant(session, slug, env.clock(), uuid4())


def events(env, slug_tenant):
    with transaction(env.engine) as session:
        return [
            row.event_type
            for row in session.scalars(
                select(TenantLifecycleEvent)
                .where(TenantLifecycleEvent.tenant_id == slug_tenant)
                .order_by(TenantLifecycleEvent.occurred_at, TenantLifecycleEvent.event_type)
            )
        ]


# ------------------------------------------------------------------ profile API


@pytest.mark.parametrize("role", ["admin", "analyst", "viewer"])
def test_every_role_reads_only_its_own_tenant_profile(auth_env, role):
    env = auth_env
    signin(env, role)
    response = env.client.get(PROFILE)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["id"] == str(env.scope.tenant_id) and data["slug"] == "lab-a"
    assert data["lifecycle_state"] == "active"
    assert set(data) == {"id", "slug", "display_name", "lifecycle_state", "created_at"}
    assert (
        env.client.get(PROFILE + "?tenant_id=" + str(env.foreign_scope.tenant_id)).status_code
        == 422
    )


def test_profile_requires_a_session(auth_env):
    assert auth_env.client.get(PROFILE).status_code == 401
    assert auth_env.client.patch(PROFILE, json={"display_name": "x"}).status_code == 401


def test_only_administrators_rename_and_only_the_display_name(auth_env):
    env = auth_env
    for role in ("analyst", "viewer"):
        info = signin(env, role)
        denied = env.client.patch(
            PROFILE, headers=mutation_headers(info), json={"display_name": "Renamed lab"}
        )
        assert denied.status_code == 403
    info = signin(env, "admin")
    headers = mutation_headers(info)
    assert env.client.patch(PROFILE, json={"display_name": "No csrf"}).status_code == 403
    for payload in (
        {"display_name": "Renamed lab", "slug": "other-lab"},
        {"display_name": "Renamed lab", "lifecycle_state": "suspended"},
        {"slug": "other-lab"},
        {"display_name": ""},
        {"display_name": "   "},
        {"display_name": "bad\x07name"},
        {"display_name": "x" * 101},
        {},
    ):
        assert env.client.patch(PROFILE, headers=headers, json=payload).status_code == 422
    renamed = env.client.patch(PROFILE, headers=headers, json={"display_name": "  Renamed lab  "})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["display_name"] == "Renamed lab" and renamed.json()["slug"] == "lab-a"
    assert env.client.get(PROFILE).json()["display_name"] == "Renamed lab"
    with transaction(env.engine) as session:
        audit = session.scalars(
            select(AuditEvent).where(
                AuditEvent.tenant_id == env.scope.tenant_id, AuditEvent.action == "tenant.updated"
            )
        ).all()
        assert len(audit) == 1 and audit[0].details["fields_changed"] == ["display_name"]
        assert verify_chain(session, env.scope).valid
        # Same value again records nothing new.
    again = env.client.patch(PROFILE, headers=headers, json={"display_name": "Renamed lab"})
    assert again.status_code == 200
    with transaction(env.engine) as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.action == "tenant.updated")
            )
            == 1
        )


def test_a_rename_in_one_tenant_never_touches_another(auth_env):
    env = auth_env
    info = signin(env, "admin")
    other = signin(env, "foreign", tenant="lab-b")
    assert (
        env.client.patch(
            PROFILE, headers=mutation_headers(other), json={"display_name": "B renamed"}
        ).status_code
        == 200
    )
    assert env.client.get(PROFILE).json()["slug"] == "lab-b"
    signin(env, "admin")
    mine = env.client.get(PROFILE).json()
    assert mine["slug"] == "lab-a" and mine["display_name"] == "Fictional lab"
    assert info["user"]["tenant_id"] == str(env.scope.tenant_id)


# ------------------------------------------------------------------ suspension


def test_suspended_tenant_refuses_login_sessions_and_sensor_tokens_and_resume_restores(
    sensor_env,
):
    env = sensor_env
    auth, client = env.auth, env.auth.client
    session = signin(auth, "admin")
    assert client.get("/api/v1/auth/me").status_code == 200
    ok = client.post("/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body())
    assert ok.status_code == 200, ok.text

    assert suspend(auth) == "changed"
    # Existing browser session: revoked.
    assert client.get("/api/v1/auth/me").status_code == 401
    with transaction(auth.engine) as db:
        live = db.scalar(
            select(func.count())
            .select_from(BrowserSession)
            .where(
                BrowserSession.tenant_id == auth.scope.tenant_id,
                BrowserSession.revoked_at.is_(None),
            )
        )
        assert live == 0
    # Sensor token: heartbeat and ingest refused before any processing.
    beat = client.post("/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body())
    assert beat.status_code == 403 and beat.json()["error"]["code"] == "tenant_suspended"
    for path in ("/api/v1/ingest/zeek/connections", "/api/v1/ingest/zeek/dns"):
        refused = client.post(path, headers=bearer(env), json={})
        assert refused.status_code == 403 and refused.json()["error"]["code"] == "tenant_suspended"
    # A wrong token still reveals nothing about the tenant state.
    wrong = client.post(
        "/api/v1/sensor/heartbeat", headers=bearer(env, "mgs1." + "A" * 150), json=heartbeat_body()
    )
    assert wrong.status_code == 401
    # Login: valid credentials get the suspended answer; invalid ones the generic one.
    body = {"tenant_slug": "lab-a", "username": "admin", "password": auth.passphrase}
    denied = client.post("/api/v1/auth/login", headers={"Origin": ORIGIN}, json=body)
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "tenant_suspended"
    assert "set-cookie" not in denied.headers
    bad = client.post(
        "/api/v1/auth/login",
        headers={"Origin": ORIGIN},
        # pragma: allowlist nextline secret
        json={**body, "password": "wrong-password-value"},
    )
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "invalid_credentials"
    # The other tenant is untouched.
    assert client.get("/api/v1/auth/me").status_code == 401
    with TestClient(auth.app) as other_client:
        other = signin(auth, "foreign", client=other_client, tenant="lab-b")
        assert other_client.get(PROFILE).json()["slug"] == "lab-b"
        assert other["user"]["tenant_id"] == str(auth.foreign_scope.tenant_id)

    # Idempotent: a second suspend records nothing.
    assert suspend(auth) == "unchanged"
    assert events(auth, auth.scope.tenant_id) == ["suspended"]

    assert resume(auth) == "changed"
    assert resume(auth) == "unchanged"
    assert events(auth, auth.scope.tenant_id) == ["resumed", "suspended"]
    # Old sessions stay revoked; a new login and the old sensor token work again.
    assert session["csrf_token"]
    assert client.get("/api/v1/auth/me").status_code == 401
    signin(auth, "admin")
    assert client.get(PROFILE).json()["lifecycle_state"] == "active"
    again = client.post("/api/v1/sensor/heartbeat", headers=bearer(env), json=heartbeat_body())
    assert again.status_code == 200, again.text
    with transaction(auth.engine) as db:
        actions = list(
            db.scalars(
                select(AuditEvent.action)
                .where(
                    AuditEvent.tenant_id == auth.scope.tenant_id,
                    AuditEvent.action.in_(["tenant.suspended", "tenant.resumed"]),
                )
                .order_by(AuditEvent.sequence)
            )
        )
        assert actions == ["tenant.suspended", "tenant.resumed"]
        assert verify_chain(db, auth.scope).valid
        denied_logins = db.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(
                AuditEvent.tenant_id == auth.scope.tenant_id,
                AuditEvent.action == "auth.login",
                AuditEvent.details["reason_code"].astext == "tenant_suspended",
            )
        )
        assert denied_logins == 1


def test_a_session_that_somehow_survives_suspension_is_still_refused(auth_env):
    env = auth_env
    signin(env, "admin")
    with transaction(env.engine) as session:
        session.execute(
            text("UPDATE tenants SET lifecycle_state = 'suspended' WHERE id = :t"),
            {"t": env.scope.tenant_id},
        )
    response = env.client.get(PROFILE)
    assert response.status_code == 403 and response.json()["error"]["code"] == "tenant_suspended"
    assert env.client.get("/api/v1/devices").status_code == 403


def test_suspending_an_unknown_tenant_changes_nothing(auth_env):
    with pytest.raises(Exception) as caught:
        suspend(auth_env, "no-such-lab")
    assert getattr(caught.value, "status", None) == 404


def test_lifecycle_events_are_append_only_and_constrained(auth_env):
    env = auth_env
    suspend(env)
    for statement in (
        "UPDATE tenant_lifecycle_events SET reason_code = 'edited'",
        "DELETE FROM tenant_lifecycle_events",
        "TRUNCATE tenant_lifecycle_events",
    ):
        with pytest.raises(DBAPIError, match="append-only"):
            with transaction(env.engine) as session:
                session.execute(text(statement))
    with pytest.raises(DBAPIError):
        with transaction(env.engine) as session:
            session.execute(
                text(
                    "INSERT INTO tenant_lifecycle_events "
                    "(tenant_id, event_type, from_state, to_state, reason_code, occurred_at) "
                    "VALUES (:t, 'resumed', 'active', 'active', 'x', now())"
                ),
                {"t": env.scope.tenant_id},
            )
    with pytest.raises(DBAPIError):
        with transaction(env.engine) as session:
            session.execute(
                text("UPDATE tenants SET lifecycle_state = 'deleted' WHERE id = :t"),
                {"t": env.scope.tenant_id},
            )
    assert events(env, env.scope.tenant_id) == ["suspended"]


# ------------------------------------------------------------------ onboarding


def settings_for(url: str, **overrides) -> Settings:
    values = {
        "_env_file": None,
        "app_env": "development",
        "database_url": url,
        "session_secret": "s" * 40,
        "sensor_token_pepper": "p" * 40,
    }
    return Settings(**{**values, **overrides})


def onboard(env, path, slug="lab-new", admin="admin"):
    with transaction(env.engine) as session:
        return onboard_tenant(
            session,
            path,
            slug=slug,
            display_name="Fictional new lab",
            admin_username=admin,
            passwords=Passwords(),
            now=env.clock(),
        )


def test_onboarding_creates_tenant_admin_event_and_a_working_one_time_bundle(auth_env, tmp_path):
    env = auth_env
    path = tmp_path / "lab-new" / "credentials.json"
    result = onboard(env, path)
    assert result.status == "created"
    bundle = operator.TenantBundle.model_validate_json(path.read_bytes())
    assert bundle.admin_password.get_secret_value() not in repr(bundle)
    with transaction(env.engine) as session:
        tenant = session.get(Tenant, result.tenant_id)
        assert tenant.slug == "lab-new" and tenant.lifecycle_state == "active"
        admin = session.scalar(select(User).where(User.tenant_id == tenant.id))
        assert admin.role.value == "admin" and admin.password_hash.startswith("$argon2id$")
        assert bundle.admin_password.get_secret_value() not in admin.password_hash
        actions = list(
            session.scalars(
                select(AuditEvent.action)
                .where(AuditEvent.tenant_id == tenant.id)
                .order_by(AuditEvent.sequence)
            )
        )
        assert actions == ["tenant.created", "user.created"]
    assert events(env, result.tenant_id) == ["onboarded"]
    login = env.client.post(
        "/api/v1/auth/login",
        headers={"Origin": ORIGIN},
        json={
            "tenant_slug": "lab-new",
            "username": "admin",
            "password": bundle.admin_password.get_secret_value(),
        },
    )
    assert login.status_code == 200, login.text
    assert env.client.get(PROFILE).json()["slug"] == "lab-new"
    # The new tenant sees nothing of the others.
    assert env.client.get("/api/v1/users").json()["items"][0]["tenant_id"] == str(result.tenant_id)
    assert len(env.client.get("/api/v1/users").json()["items"]) == 1
    # Safe retry with the same bundle is a no-op; the credential is not reissued.
    assert onboard(env, path).status == "already_onboarded"
    assert path.read_bytes() == bundle.delivery_bytes()


def test_slug_collisions_are_refused_and_never_overwrite(auth_env, tmp_path):
    env = auth_env
    onboard(env, tmp_path / "a" / "credentials.json")
    with pytest.raises(OperatorError, match="slug_conflict"):
        onboard(env, tmp_path / "b" / "credentials.json")
    # An existing seeded tenant (no bundle) collides as well.
    with pytest.raises(OperatorError, match="slug_conflict"):
        onboard(env, tmp_path / "c" / "credentials.json", slug="lab-a")
    # A bundle for another slug or admin name is a conflict, not silently reused.
    with pytest.raises(OperatorError, match="bundle_conflict"):
        onboard(env, tmp_path / "a" / "credentials.json", slug="lab-other")
    with pytest.raises(OperatorError, match="bundle_conflict"):
        onboard(env, tmp_path / "a" / "credentials.json", admin="someone")
    with transaction(env.engine) as session:
        assert (
            session.scalar(select(func.count()).select_from(Tenant).where(Tenant.slug == "lab-new"))
            == 1
        )
    # Database-level uniqueness backs the check.
    with pytest.raises(Exception, match="duplicate|unique|conflict"):
        with transaction(env.engine) as session:
            session.add(Tenant(slug="lab-new", display_name="Fictional duplicate"))


@pytest.mark.parametrize(
    "slug", ["", "A", "a", "1abc", "has space", "x" * 64, "under_score", "../escape"]
)
def test_invalid_slugs_are_refused_before_any_write(auth_env, tmp_path, slug):
    with pytest.raises(OperatorError, match="invalid_input"):
        onboard(auth_env, tmp_path / "x" / "credentials.json", slug=slug)
    assert not (tmp_path / "x").exists()


def test_failed_commit_keeps_the_bundle_for_a_safe_retry(auth_env, tmp_path):
    env = auth_env
    path = tmp_path / "lab-new" / "credentials.json"
    with pytest.raises(RuntimeError):
        with transaction(env.engine) as session:
            onboard_tenant(
                session,
                path,
                slug="lab-new",
                display_name="Fictional new lab",
                admin_username="admin",
                passwords=Passwords(),
                now=env.clock(),
            )
            raise RuntimeError("simulated commit failure")
    first = path.read_bytes()
    with transaction(env.engine) as session:
        assert session.scalar(select(Tenant.id).where(Tenant.slug == "lab-new")) is None
    assert onboard(env, path).status == "created"
    assert path.read_bytes() == first


# ------------------------------------------------------------------ operator plane refusal


# pragma: allowlist nextline secret
LAB = "postgresql+psycopg://mediguard:pw@127.0.0.1:55441/mediguard_dev"


@pytest.mark.parametrize(
    "changes",
    [
        {"app_env": "production", "web_origin": "https://lab.example"},
        {"app_env": "demo", "web_origin": "https://lab.example"},
        {"app_env": "test"},
        # pragma: allowlist nextline secret
        {"database_url": "postgresql+psycopg://mediguard:pw@db.example.org:5432/mediguard_dev"},
        # pragma: allowlist nextline secret
        {"database_url": "postgresql+psycopg://mediguard:pw@10.0.0.5:55441/mediguard_dev"},
        # pragma: allowlist nextline secret
        {"database_url": "postgresql+psycopg://mediguard:pw@127.0.0.1:6000/mediguard_dev"},
        # pragma: allowlist nextline secret
        {"database_url": "postgresql+psycopg://mediguard:pw@127.0.0.1:55441/customer_prod"},
        # pragma: allowlist nextline secret
        {"database_url": "postgresql+psycopg://admin:pw@127.0.0.1:55441/mediguard_dev"},
        # pragma: allowlist nextline secret
        {"database_url": "postgresql+psycopg://mediguard:pw@127.0.0.1:55441/mediguard_dev?host=x"},
        {"database_url": None},
    ],
)
def test_operator_commands_refuse_outside_the_lab(changes, capsys, tmp_path, monkeypatch):
    values = {"database_url": LAB, **changes}
    settings = settings_for(values.pop("database_url"), **values)
    with pytest.raises(OperatorError, match="lab_configuration_required"):
        validate_lab(settings)

    # The command entry point refuses before it creates an engine or touches a file.
    def forbidden(*_args, **_kwargs):
        raise AssertionError("database access before the lab check")

    monkeypatch.setattr(operator, "database_engine", forbidden)
    for argv in (
        ["onboard", "--slug", "lab-x", "--name", "Fictional lab"],
        ["suspend", "--slug", "lab-x"],
        ["resume", "--slug", "lab-x"],
    ):
        assert run(argv, settings=settings, root=tmp_path) == 1
        assert "error: lab_configuration_required" in capsys.readouterr().out
    assert not (tmp_path / "data").exists()


def test_the_lab_configuration_is_accepted_and_output_never_prints_secrets(capsys):
    settings = settings_for(LAB)
    validate_lab(settings)
    assert run(["suspend", "--slug", "BAD SLUG"], settings=settings) == 1
    out = capsys.readouterr().out
    assert "invalid_input" in out and "pw" not in out and "s" * 40 not in out


def test_mg_wrapper_exposes_the_three_commands_and_requires_a_slug():
    import subprocess
    import sys

    for task in ("tenant-onboard", "tenant-suspend", "tenant-resume"):
        result = subprocess.run(
            [sys.executable, "scripts/mg.py", task],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 2 and "--slug" in result.stderr


# ------------------------------------------------------------------ migration


def test_migration_roundtrip_and_downgrade_refuses_lifecycle_history(auth_env):
    env = auth_env
    with env.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0050_external_imports")
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
        assert (
            connection.scalar(text("SELECT count(*) FROM tenants WHERE lifecycle_state = 'active'"))
            >= 2
        )
    suspend(env)
    resume(env)
    with pytest.raises(RuntimeError, match="lifecycle history"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0050_external_imports")
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
