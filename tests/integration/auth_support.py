import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mediguard_api.audit.service import AuditActor
from mediguard_api.auth.models import Role
from mediguard_api.auth.service import provision_user
from mediguard_api.db import transaction
from mediguard_api.main import create_app
from mediguard_api.settings import Settings
from mediguard_api.tenancy.repository import TenantScope, create_tenant
from sqlalchemy.engine import Engine

ORIGIN = "http://127.0.0.1:3000"
COOKIE = "mediguard_session"


@dataclass
class Clock:
    now: datetime

    def __call__(self) -> datetime:
        return self.now


@dataclass
class AuthEnvironment:
    engine: Engine
    app: FastAPI
    client: TestClient
    scope: TenantScope
    foreign_scope: TenantScope
    ids: dict[str, UUID]
    passphrase: str = field(repr=False)
    encoded: str = field(repr=False)
    settings: Settings
    clock: Clock


@pytest.fixture(scope="module")
def credential() -> tuple[str, str]:
    value = secrets.token_urlsafe(24)
    return value, PasswordHasher().hash(value)


@pytest.fixture
def auth_env(pg_engine: Engine, credential: tuple[str, str]):
    scope, foreign_scope = TenantScope(uuid4()), TenantScope(uuid4())
    ids = {name: uuid4() for name in ["admin", "analyst", "viewer", "foreign"]}
    with transaction(pg_engine) as session:
        for selected, slug in [(scope, "lab-a"), (foreign_scope, "lab-b")]:
            create_tenant(
                session, tenant_id=selected.tenant_id, slug=slug, display_name="Fictional lab"
            )
        for name, role in [
            ("admin", Role.ADMIN),
            ("analyst", Role.ANALYST),
            ("viewer", Role.VIEWER),
            ("foreign", Role.ADMIN),
        ]:
            provision_user(
                session,
                scope if name != "foreign" else foreign_scope,
                actor=AuditActor(actor_type="system"),
                user_id=ids[name],
                username=name,
                display_name="Fictional " + name,
                password_hash=credential[1],
                role=role,
                request_id=uuid4(),
            )
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url=None,
        session_secret=secrets.token_hex(32),
        sensor_token_pepper=secrets.token_hex(32),
        session_cookie_secure=False,
        api_allowed_hosts=["testserver"],
        web_origin=ORIGIN,
    )
    app = create_app(settings, engine=pg_engine)
    clock = Clock(datetime(2026, 11, 5, 12, 0, tzinfo=UTC))
    app.state.auth.clock = clock
    with TestClient(app) as client:
        yield AuthEnvironment(
            pg_engine,
            app,
            client,
            scope,
            foreign_scope,
            ids,
            credential[0],
            credential[1],
            settings,
            clock,
        )


def signin(
    env: AuthEnvironment,
    name: str = "admin",
    *,
    client: TestClient | None = None,
    tenant: str = "lab-a",
) -> dict:
    response = (client or env.client).post(
        "/api/v1/auth/login",
        headers={"Origin": ORIGIN},
        json={"tenant_slug": tenant, "username": name, "password": env.passphrase},
    )
    assert response.status_code == 200, response.text
    return response.json()


def mutation_headers(session: dict) -> dict[str, str]:
    return {"Origin": ORIGIN, "X-CSRF-Token": session["csrf_token"]}
